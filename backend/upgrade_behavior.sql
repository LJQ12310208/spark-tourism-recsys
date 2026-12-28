-- 仅供已有 v1 MySQL 表升级，在确认备份和原表定义后由建表负责人执行一次。
-- 保持旧枚举的相对顺序。新库直接使用 python -m backend.app --init-db。
ALTER TABLE fact_user_behavior
    MODIFY behavior_type ENUM('view','fav','rate','unfav') NOT NULL,
    ADD INDEX idx_beh_latest (user_id, spot_id, behavior_type, created_at, id);
-- 约定旧模拟账号都在低号段，之后的线上账号与其隔离。
ALTER TABLE sys_user AUTO_INCREMENT = 100000001;
