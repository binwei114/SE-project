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

    async def detail(self, mentor_id):
        await self.session.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ'))
        item = await self.get(mentor_id)
        records = await self.session.execute(select(ReviewRecord.__table__).where(ReviewRecord.mentor_id == mentor_id).order_by(ReviewRecord.created_at, ReviewRecord.id))
        return dict(item=item, review_records=[dict(row) for row in records.mappings()])

    async def submit(self, payload):
        result = await self.session.execute(insert(Mentor).values(**payload.model_dump(mode='json')).returning(Mentor.id))
        mentor_id = result.scalar_one()
        await self.record(mentor_id, 'submit', '', 'anonymous', None, 'pending')
        await self.session.commit()
        return dict(id=mentor_id, status='pending', message='已提交，等待审核')

    async def record(self, mentor_id, action, reason, reviewer, previous, target):
        await self.session.execute(insert(ReviewRecord).values(mentor_id=mentor_id, decision=action, reason=reason, reviewer=reviewer, previous_status=previous, new_status=target))

    async def transition(self, mentor_id, action, reason, reviewer):
        source, target = {'approve': ('pending', 'approved'), 'reject': ('pending', 'rejected'), 'withdraw': ('approved', 'withdrawn'), 'restore': ('withdrawn', 'pending')}[action]
        item = (await self.session.execute(select(Mentor.__table__).where(Mentor.id == mentor_id).with_for_update())).mappings().first()
        if item is None:
            raise HTTPException(404, '导师条目不存在')
        item = dict(item)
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
