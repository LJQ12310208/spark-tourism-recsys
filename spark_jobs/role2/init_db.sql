CREATE DATABASE IF NOT EXISTS tourism_recsys CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE tourism_recsys;
CREATE TABLE IF NOT EXISTS dim_scenic_spot (
  spot_id INT NOT NULL PRIMARY KEY,
  spot_name VARCHAR(128) NOT NULL,
  province VARCHAR(32) NOT NULL,
  city VARCHAR(32) NOT NULL,
  level VARCHAR(8) DEFAULT '其他',
  rating DECIMAL(3,2) NULL,
  price DECIMAL(10,2) NULL,
  sales INT NULL,
  tags TEXT NULL,
  intro TEXT NULL,
  comment_text TEXT NULL,
  suggested_season VARCHAR(32) NULL,
  suggested_duration VARCHAR(32) NULL,
  address VARCHAR(255) NULL,
  img_url VARCHAR(512) NULL,
  lng DOUBLE NULL,
  lat DOUBLE NULL,
  coord_sys VARCHAR(16) DEFAULT 'WGS84',
  cluster_id INT NULL,
  KEY idx_spot_geo (province,city),
  KEY idx_spot_level (level),
  KEY idx_spot_cluster (cluster_id),
  CONSTRAINT chk_spot_price CHECK (price IS NULL OR price >= 0),
  CONSTRAINT chk_spot_rating CHECK (rating IS NULL OR rating BETWEEN 0 AND 5)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
