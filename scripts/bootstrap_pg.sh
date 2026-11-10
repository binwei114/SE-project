#!/usr/bin/env bash
# 用户态安装 PostgreSQL 16 + pgvector（PAI-DSW 非特权容器用）
# 用法：bash scripts/bootstrap_pg.sh
# 可选环境变量：PG_VERSION / PG_SOURCE_URL / PGVECTOR_REF / PG_PREFIX / PGDATA / PGPORT
set -euo pipefail

PG_VERSION="${PG_VERSION:-16.4}"
# 默认走阿里云镜像；可用 PG_SOURCE_URL 覆盖为完整 tar.bz2 地址
PG_SOURCE_URL="${PG_SOURCE_URL:-https://mirrors.aliyun.com/postgresql/source/v${PG_VERSION}/postgresql-${PG_VERSION}.tar.bz2}"
PGVECTOR_REF="${PGVECTOR_REF:-v0.8.0}"
PG_PREFIX="${PG_PREFIX:-$HOME/pgsql}"
PGDATA="${PGDATA:-$HOME/pgdata}"
PGPORT="${PGPORT:-55432}"
RUN_DIR="${RUN_DIR:-$HOME/pgsql-run}"
BUILD_DIR="${BUILD_DIR:-$HOME/pg-build}"
DB_NAME="${DB_NAME:-mentor_db}"

export PATH="$PG_PREFIX/bin:$PATH"
export LD_LIBRARY_PATH="$PG_PREFIX/lib:${LD_LIBRARY_PATH:-}"

log() { printf '\n[%s] %s\n' "$(date '+%H:%M:%S')" "$*"; }
need() { command -v "$1" >/dev/null 2>&1 || { echo "缺少命令：$1" >&2; exit 1; }; }

need curl
need tar
need make
need gcc
need git

mkdir -p "$BUILD_DIR" "$RUN_DIR" "$(dirname "$PGDATA")"

if [[ ! -x "$PG_PREFIX/bin/postgres" ]]; then
  log "下载 PostgreSQL ${PG_VERSION} 源码"
  cd "$BUILD_DIR"
  if [[ -f "postgresql-${PG_VERSION}.tar.bz2" ]] && \
     ! tar -tjf "postgresql-${PG_VERSION}.tar.bz2" >/dev/null 2>&1; then
    log "已有压缩包损坏，重新下载"
    rm -f "postgresql-${PG_VERSION}.tar.bz2"
  fi
  if [[ ! -f "postgresql-${PG_VERSION}.tar.bz2" ]]; then
    tmp_tar="postgresql-${PG_VERSION}.tar.bz2.part"
    rm -f "$tmp_tar"
    curl -fL --retry 3 -o "$tmp_tar" "$PG_SOURCE_URL"
    mv "$tmp_tar" "postgresql-${PG_VERSION}.tar.bz2"
  fi
  if [[ ! -d "postgresql-${PG_VERSION}" ]]; then
    tar -xjf "postgresql-${PG_VERSION}.tar.bz2"
  fi

  log "编译 PostgreSQL（--without-readline --without-zlib --without-icu，避开无 root 装开发头文件）"
  cd "postgresql-${PG_VERSION}"
  ./configure --prefix="$PG_PREFIX" --without-readline --without-zlib --without-icu
  make -j"$(nproc)"
  make install
else
  log "已存在 $PG_PREFIX/bin/postgres，跳过 PostgreSQL 编译"
fi

if [[ ! -f "$PGDATA/PG_VERSION" ]]; then
  log "初始化数据目录 $PGDATA"
  "$PG_PREFIX/bin/initdb" -D "$PGDATA" --locale=C --encoding=UTF8 --auth=trust
  cat >> "$PGDATA/postgresql.conf" <<CONF

# 课程演示用本地配置（仅监听 127.0.0.1）
listen_addresses = '127.0.0.1'
port = ${PGPORT}
unix_socket_directories = '${RUN_DIR}'
CONF
else
  log "已存在 $PGDATA/PG_VERSION，跳过 initdb"
fi

if "$PG_PREFIX/bin/pg_ctl" -D "$PGDATA" status >/dev/null 2>&1; then
  log "PostgreSQL 已在运行"
else
  log "启动 PostgreSQL（端口 ${PGPORT}）"
  "$PG_PREFIX/bin/pg_ctl" -D "$PGDATA" -l "$PGDATA/postgres.log" \
    -o "-p ${PGPORT} -k ${RUN_DIR}" start
fi

for _ in $(seq 1 30); do
  if "$PG_PREFIX/bin/pg_isready" -h 127.0.0.1 -p "$PGPORT" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
"$PG_PREFIX/bin/pg_isready" -h 127.0.0.1 -p "$PGPORT"

if ! "$PG_PREFIX/bin/psql" -h 127.0.0.1 -p "$PGPORT" -d postgres -tAc \
  "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1; then
  log "创建数据库 ${DB_NAME}"
  "$PG_PREFIX/bin/createdb" -h 127.0.0.1 -p "$PGPORT" "$DB_NAME"
fi

if [[ ! -x "$PG_PREFIX/lib/postgresql/vector.so" ]]; then
  log "下载并编译 pgvector ${PGVECTOR_REF}"
  cd "$BUILD_DIR"
  if [[ ! -d pgvector ]]; then
    git clone --depth 1 --branch "$PGVECTOR_REF" https://github.com/pgvector/pgvector.git       || git clone --depth 1 https://github.com/pgvector/pgvector.git
  fi
  cd pgvector
  make PG_CONFIG="$PG_PREFIX/bin/pg_config"
  make install PG_CONFIG="$PG_PREFIX/bin/pg_config"
else
  log "已存在 vector.so，跳过 pgvector 编译"
fi

log "启用 vector 扩展"
"$PG_PREFIX/bin/psql" -h 127.0.0.1 -p "$PGPORT" -d "$DB_NAME" \
  -c "CREATE EXTENSION IF NOT EXISTS vector;"
"$PG_PREFIX/bin/psql" -h 127.0.0.1 -p "$PGPORT" -d "$DB_NAME" \
  -c "SELECT version();" -c "SELECT '[1,2,3]'::vector;"

cat <<INFO

完成。后端 .env 使用：

DATABASE_URL=postgresql+asyncpg://$(id -un)@127.0.0.1:${PGPORT}/${DB_NAME}

启动/停止：
  $PG_PREFIX/bin/pg_ctl -D $PGDATA -l $PGDATA/postgres.log -o "-p $PGPORT -k $RUN_DIR" start
  $PG_PREFIX/bin/pg_ctl -D $PGDATA stop

注意：trust 认证只用于本地课程演示；pgdata 在容器重启后可能丢失，演示前请确认。
INFO
