"""PostgreSQL 单表仓储；状态迁移持行锁，与审核记录原子提交。"""
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from fastapi import HTTPException
from app.core.config import settings


class MentorRepository:
    @contextmanager
    def connect(self):
        try:
            with psycopg.connect(settings.DATABASE_URL.replace('postgresql+asyncpg://', 'postgresql://'), row_factory=dict_row, connect_timeout=5) as conn:
                yield conn
        except psycopg.Error as exc:
            raise HTTPException(503, '数据库暂不可用，请稍后重试') from exc

    def list(self, page, page_size, status='approved', college=None, directions=None, tags=None):
        clauses, args = ['status = %s'], [status]
        if college:
            clauses.append('strpos(lower(college), lower(%s)) > 0')
            args.append(college)
        for field, values in [('research_directions', directions), ('tags', tags)]:
            if values:
                clauses.append(f'{field} && %s::text[]')
                args.append(values)
        where = ' AND '.join(clauses)
        order = 'created_at, id' if status == 'pending' else 'id'
        with self.connect() as conn:
            # One snapshot for count and page, even while another request publishes.
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            total = conn.execute(f'SELECT count(*) AS n FROM mentors WHERE {where}', args).fetchone()['n']
            rows = conn.execute(f'SELECT * FROM mentors WHERE {where} ORDER BY {order} LIMIT %s OFFSET %s', args + [page_size, (page-1)*page_size]).fetchall()
            return dict(items=rows, total=total, page=page, page_size=page_size)

    def get(self, mentor_id, public=False):
        with self.connect() as conn:
            row = conn.execute('SELECT * FROM mentors WHERE id=%s' + (" AND status='approved'" if public else ''), [mentor_id]).fetchone()
            if not row:
                raise HTTPException(404, '导师条目不存在')
            return row

    def detail(self, mentor_id):
        with self.connect() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            item = conn.execute('SELECT * FROM mentors WHERE id=%s', [mentor_id]).fetchone()
            if not item:
                raise HTTPException(404, '导师条目不存在')
            records = conn.execute('SELECT * FROM review_records WHERE mentor_id=%s ORDER BY created_at, id', [mentor_id]).fetchall()
            return dict(item=item, review_records=records)

    def submit(self, payload):
        data = payload.model_dump(mode='json')
        data['papers'] = Jsonb(data['papers'])
        fields = ', '.join(data)
        with self.connect() as conn:
            item = conn.execute(f'INSERT INTO mentors ({fields}) VALUES ({", ".join(["%s"]*len(data))}) RETURNING *', list(data.values())).fetchone()
            self.record(conn, item['id'], 'submit', '', 'anonymous', None, 'pending')
            return dict(id=item['id'], status='pending', message='已提交，等待审核')

    @staticmethod
    def record(conn, mentor_id, action, reason, reviewer, previous, target):
        conn.execute('INSERT INTO review_records (mentor_id, decision, reason, reviewer, previous_status, new_status) VALUES (%s,%s,%s,%s,%s,%s)', [mentor_id, action, reason, reviewer, previous, target])

    def transition(self, mentor_id, action, reason, reviewer):
        source, target = {'approve': ('pending', 'approved'), 'reject': ('pending', 'rejected'), 'withdraw': ('approved', 'withdrawn'), 'restore': ('withdrawn', 'pending')}[action]
        with self.connect() as conn:
            item = conn.execute('SELECT * FROM mentors WHERE id=%s FOR UPDATE', [mentor_id]).fetchone()
            if not item:
                raise HTTPException(404, '导师条目不存在')
            if item['status'] == target:
                record = conn.execute('SELECT reason FROM review_records WHERE mentor_id=%s AND decision=%s ORDER BY id DESC LIMIT 1', [mentor_id, action]).fetchone()
                return self.result(item, action, record['reason'] if record else '')
            if item['status'] != source:
                return {'code': 409, 'message': '当前状态不允许此操作', 'data': {'status': item['status']}}
            # Publication commits before the external embedding request.
            embedding = 'pending' if action == 'approve' else 'not_applicable'
            item = conn.execute('UPDATE mentors SET status=%s, embedding_status=%s WHERE id=%s RETURNING *', [target, embedding, mentor_id]).fetchone()
            self.record(conn, mentor_id, action, reason, reviewer, source, target)
            if action != 'approve':
                conn.execute('DELETE FROM mentor_embeddings WHERE mentor_id=%s', [mentor_id])
        if action == 'approve':
            try:
                item['embedding_status'] = self.index(item)
            except HTTPException:
                # Index SQL errors must not reverse the already committed approval.
                with self.connect() as conn:
                    conn.execute("UPDATE mentors SET embedding_status='failed' WHERE id=%s AND status='approved' AND updated_at=%s", [item['id'], item['updated_at']])
                item['embedding_status'] = 'failed'
        return self.result(item, action, reason)

    @staticmethod
    def result(item, action, reason):
        data = dict(id=item['id'], status=item['status'])
        if action == 'approve':
            data['embedding_status'] = item['embedding_status']
        if action in ('reject', 'withdraw'):
            data['reason'] = reason
        return data

    def index(self, item):
        from app.services.mentor_embedding import embed
        try:
            vector = embed(item)
        except Exception:
            vector = None
        with self.connect() as conn:
            current = conn.execute('SELECT status, updated_at FROM mentors WHERE id=%s FOR UPDATE', [item['id']]).fetchone()
            # Avoid a late embedding resurrecting an entry withdrawn/restored meanwhile.
            if current['status'] != 'approved' or current['updated_at'] != item['updated_at']:
                return 'not_applicable'
            status = 'ready' if vector is not None else 'failed'
            if vector is not None:
                conn.execute('INSERT INTO mentor_embeddings (mentor_id, embedding, model, source_fields) VALUES (%s,%s::vector,%s,%s) ON CONFLICT (mentor_id) DO UPDATE SET embedding=EXCLUDED.embedding, model=EXCLUDED.model, source_fields=EXCLUDED.source_fields, updated_at=now()', [item['id'], str(vector), settings.EMBEDDING_MODEL, ['research_directions', 'topics', 'description', 'tags']])
            conn.execute('UPDATE mentors SET embedding_status=%s WHERE id=%s', [status, item['id']])
            return status


repository = MentorRepository()


def get_repository():
    return repository
