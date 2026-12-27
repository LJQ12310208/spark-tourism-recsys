USE tourism_recsys;

-- 查询实际连接的实例、全表数量和有链接的数量，结果只占一行
SELECT @@hostname AS host_name, @@port AS port, @@server_uuid AS server_uuid,
       DATABASE() AS db_name, COUNT(*) AS total,
       COUNT(NULLIF(TRIM(img_url), '')) AS with_image_url,
       COUNT(*) - COUNT(NULLIF(TRIM(img_url), '')) AS missing_image_url,
       COUNT(DISTINCT NULLIF(TRIM(img_url), '')) AS distinct_urls
FROM dim_scenic_spot;

-- 检查按主键排序的前一千条，以及一千条以后的记录
SELECT COUNT(*) AS first_page, COUNT(NULLIF(img_url,'')) AS with_url
FROM (SELECT img_url FROM dim_scenic_spot ORDER BY spot_id LIMIT 1000) AS first_page;
SELECT spot_id, spot_name, city, img_url FROM dim_scenic_spot
ORDER BY spot_id LIMIT 1000, 10;

-- 按城市和图片链接查找，链接放在第一列
SELECT img_url, spot_name, province, city, spot_id
FROM dim_scenic_spot
WHERE img_url LIKE 'https://%' AND province='福建省'
ORDER BY (spot_name IN ('三坊七巷','鼓浪屿')) DESC, spot_id LIMIT 50;

-- 多个景点共用的高频链接，可能为来源站默认图
SELECT COUNT(*) AS spots, img_url FROM dim_scenic_spot
WHERE img_url LIKE 'https://%' GROUP BY img_url HAVING COUNT(*)>10 ORDER BY spots DESC;
