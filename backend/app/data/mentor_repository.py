"""导师仓储：复用全后端唯一 AsyncSession，审核状态与审计同事务提交。"""
from fastapi import Depends, HTTPException
from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Mentor, MentorEmbedding, ReviewRecord
from app.db.session import get_db_session


class MentorRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def approved_colleges(self):
        query = select(Mentor.college).where(Mentor.status == 'approved').distinct()
        return (await self.session.scalars(query)).all()

    async def list(self, page, page_size, status='approved', college=None, directions=None, tags=None):
        await self.session.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'))
        conditions = [Mentor.status == status]
        if college:
            conditions.append(func.strpos(func.lower(Mentor.college), college.lower()) > 0)
        if directions:
            conditions.append(Mentor.research_directions.overlap(directions))
        if tags:
            conditions.append(Mentor.tags.overlap(tags))
        total = await self.session.scalar(select(func.count()).select_from(Mentor).where(*conditions))
        order = (Mentor.created_at, Mentor.id) if status == 'pending' else (Mentor.id,)
        result = await self.session.execute(select(Mentor.__table__).where(*conditions).order_by(*order).limit(page_size).offset((page - 1) * page_size))
        return dict(items=[dict(row) for row in result.mappings()], total=total, page=page, page_size=page_size)

    async def get(self, mentor_id, public=False):
        query = select(Mentor.__table__).where(Mentor.id == mentor_id)
        if public:
            query = query.where(Mentor.status == 'approved')
        item = (await self.session.execute(query)).mappings().first()
        if item is None:
            raise HTTPException(404, '导师条目不存在')
        return dict(item)

    def owned_query(self, owner):
        latest_reason = (select(ReviewRecord.reason)
                         .where(ReviewRecord.mentor_id == Mentor.id, ReviewRecord.decision == 'reject')
                         .order_by(ReviewRecord.id.desc()).limit(1).scalar_subquery())
        return select(Mentor.__table__, latest_reason.label('latest_rejection_reason')).where(
            Mentor.created_by == owner)

    async def owned_list(self, owner, page, page_size):
        await self.session.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'))
        total = await self.session.scalar(select(func.count()).select_from(Mentor).where(Mentor.created_by == owner))
        query = self.owned_query(owner).order_by(Mentor.id.desc()).offset((page-1)*page_size).limit(page_size)
        rows = (await self.session.execute(query)).mappings()
        return dict(items=[dict(row) for row in rows], total=total, page=page, page_size=page_size)

    async def owned_detail(self, owner, mentor_id):
        row = (await self.session.execute(self.owned_query(owner).where(Mentor.id == mentor_id))).mappings().first()
        if row is None:
            raise HTTPException(404, '提交记录不存在')
        return dict(row)

    async def resubmit(self, owner, mentor_id, fields, expected):
        row = (await self.session.execute(select(Mentor.status, Mentor.updated_at).where(
            Mentor.id == mentor_id, Mentor.created_by == owner).with_for_update())).first()
        if row is None:
            raise HTTPException(404, '提交记录不存在')
        if row.status != 'rejected' or row.updated_at != expected:
            raise HTTPException(409, '状态或版本已变化，请刷新详情')
        version = await self.session.scalar(update(Mentor).where(Mentor.id == mentor_id).values(
            **fields, status='pending', embedding_status='not_applicable').returning(Mentor.updated_at))
        await self.record(mentor_id, 'submit', '', owner, 'rejected', 'pending')
        await self.session.commit()
        return dict(id=mentor_id, status='pending', updated_at=version)

    async def detail(self, mentor_id):
        await self.session.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'))
        item = await self.get(mentor_id)
        records = await self.session.execute(select(ReviewRecord.__table__).where(ReviewRecord.mentor_id == mentor_id).order_by(ReviewRecord.created_at, ReviewRecord.id))
        return dict(item=item, review_records=[dict(row) for row in records.mappings()])

    async def submit(self, payload, submitter: str):
        """落库待审条目并写提交审计；`submitter` 为服务端内部身份（`user:<UUID>`）。"""
        result = await self.session.execute(
            insert(Mentor)
            .values(**payload.model_dump(mode='json'), created_by=submitter)
            .returning(Mentor.id)
        )
        mentor_id = result.scalar_one()
        await self.record(mentor_id, 'submit', '', submitter, None, 'pending')
        await self.session.commit()
        return dict(id=mentor_id, status='pending', message='已提交，等待审核')

    async def record(self, mentor_id, action, reason, reviewer, previous, target):
        await self.session.execute(insert(ReviewRecord).values(mentor_id=mentor_id, decision=action, reason=reason, reviewer=reviewer, previous_status=previous, new_status=target))

    async def transition(self, mentor_id, action, reason, reviewer, expected=None):
        """状态迁移；`reviewer` 为审核操作者内部标识（`user:<UUID>`）。

        契约 §4.1 顺序：资源存在性（404）→ 本人限制（403）→ 幂等/状态机。
        本人限制先于幂等返回执行，防止"本来就是该状态"绕过。
        """
        source, target = {'approve': ('pending', 'approved'), 'reject': ('pending', 'rejected'), 'withdraw': ('approved', 'withdrawn'), 'restore': ('withdrawn', 'pending')}[action]
        item = (await self.session.execute(select(Mentor.__table__).where(Mentor.id == mentor_id).with_for_update())).mappings().first()
        if item is None:
            raise HTTPException(404, '导师条目不存在')
        item = dict(item)
        if reviewer and item['created_by'] == reviewer:
            raise HTTPException(403, '不能审核本人提交的资料')
        if action in ('approve', 'reject'):
            if expected is None:
                revised = await self.session.scalar(select(ReviewRecord.id).where(
                    ReviewRecord.mentor_id == mentor_id, ReviewRecord.decision == 'submit',
                    ReviewRecord.previous_status == 'rejected').limit(1))
                if revised:
                    raise HTTPException(409, '补正后的审核需要最新详情版本')
            elif expected != item['updated_at']:
                raise HTTPException(409, '条目版本已变化，请刷新详情')
        if item['status'] == target:
            original_reason = await self.session.scalar(select(ReviewRecord.reason).where(ReviewRecord.mentor_id == mentor_id, ReviewRecord.decision == action).order_by(ReviewRecord.id.desc()).limit(1))
            return self.result(item, action, original_reason or '')
        if item['status'] != source:
            return {'code': 409, 'message': '当前状态不允许此操作', 'data': {'status': item['status']}}
        embedding = 'pending' if action == 'approve' else 'not_applicable'
        item = dict((await self.session.execute(update(Mentor).where(Mentor.id == mentor_id).values(status=target, embedding_status=embedding).returning(*Mentor.__table__.c))).mappings().one())
        await self.record(mentor_id, action, reason, reviewer, source, target)
        if action != 'approve':
            await self.session.execute(delete(MentorEmbedding).where(MentorEmbedding.mentor_id == mentor_id))
        await self.session.commit()
        if action == 'approve':
            item['embedding_status'] = await self.index(item)
        return self.result(item, action, reason)

    @staticmethod
    def result(item, action, reason):
        data = dict(id=item['id'], status=item['status'])
        if action == 'approve':
            data['embedding_status'] = item['embedding_status']
        if action in ('reject', 'withdraw'):
            data['reason'] = reason
        return data

    async def index(self, item):
        from app.services.indexer import build_for_mentor
        try:
            status = await build_for_mentor(self.session, item['id'], snapshot=item)
            await self.session.commit()
            return status
        except SQLAlchemyError:
            await self.session.rollback()
            await self.session.execute(update(Mentor).where(Mentor.id == item['id'], Mentor.status == 'approved', Mentor.updated_at == item['updated_at']).values(embedding_status='failed'))
            await self.session.commit()
            return 'failed'


async def get_repository(session: AsyncSession = Depends(get_db_session)):
    try:
        yield MentorRepository(session)
    except (SQLAlchemyError, OSError) as exc:
        await session.rollback()
        raise HTTPException(503, '数据库暂不可用，请稍后重试') from exc
