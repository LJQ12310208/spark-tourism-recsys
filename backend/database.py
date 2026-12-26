"""表定义供本地演示和新库初始化使用，连接已有 MySQL 时不会自动修改表。"""
import os

from sqlalchemy import (
    URL, BigInteger, CheckConstraint, Column, DateTime, Enum, Float, Index, Integer,
    MetaData, Numeric, String, Table, Text, create_engine,
)

schema = MetaData()
users = Table(
    "sys_user", schema,
    Column("user_id", Integer, primary_key=True),
    Column("username", String(64), unique=True, nullable=False),
    Column("password_hash", String(255), nullable=False),
    Column("prefer_tags", String(255), nullable=False),
    Column("budget_level", Enum("low", "mid", "high")),
    Column("prefer_season", String(16)),
    mysql_auto_increment="100000001",  # 低号段预留给旧版离线模拟用户
)
spots = Table(
    "dim_scenic_spot", schema,
    Column("spot_id", Integer, primary_key=True, autoincrement=False),
    Column("spot_name", String(128), nullable=False),
    Column("province", String(32)), Column("city", String(32)),
    Column("tags", Text), Column("price", Numeric(10, 2)), Column("rating", Numeric(3, 2)),
    Column("level", String(8)), Column("sales", Integer),
    Column("intro", Text), Column("comment_text", Text),
    Column("suggested_season", String(32)), Column("suggested_duration", String(32)),
    Column("address", String(255)), Column("img_url", String(512)),
    Column("lng", Float(53)), Column("lat", Float(53)),
    Column("coord_sys", String(16), server_default="WGS84"), Column("cluster_id", Integer),
    Index("idx_spot_geo", "province", "city"),
    Index("idx_spot_level", "level"), Index("idx_spot_cluster", "cluster_id"),
)
events = Table(
    "fact_user_behavior", schema,
    Column("id", BigInteger().with_variant(Integer, "sqlite"), primary_key=True),
    Column("user_id", Integer, nullable=False), Column("spot_id", Integer, nullable=False),
    Column("behavior_type", Enum("view", "fav", "rate", "unfav"), nullable=False),
    Column("rating", Numeric(3, 2)), Column("created_at", DateTime, nullable=False),
    CheckConstraint("(behavior_type='rate' AND rating IS NOT NULL AND rating IN (1,2,3,4,5))"
                    " OR (behavior_type IN ('view','fav','unfav') AND rating IS NULL)"),
    Index("idx_beh_latest", "user_id", "spot_id", "behavior_type", "created_at", "id"),
    Index("idx_beh_time", "created_at"),
)


def mysql_url():
    return URL.create(
        "mysql+pymysql", username=os.getenv("MYSQL_USER", "root"),
        password=os.environ.get("MYSQL_PASSWORD"), host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")), database=os.getenv("MYSQL_DB", "tourism_recsys"),
        query={"charset": os.getenv("MYSQL_CHARSET", "utf8mb4")},
    )


def make_engine(url):
    if str(url).startswith("mysql"):
        return create_engine(url, pool_pre_ping=True, pool_recycle=1800,
                             connect_args={"connect_timeout": 5}, hide_parameters=True)
    return create_engine(url)
