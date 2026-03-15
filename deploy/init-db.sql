-- doc_cleaning_prod数据库初始化脚本
-- 此文件由 scripts/generate_init_sql.py 自动生成，请勿手动编辑

-- 设置字符集
SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- 创建数据库（如果不存在）
CREATE DATABASE IF NOT EXISTS `doc_cleaning_prod` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `doc_cleaning_prod`;

-- 文件清洗任务表
DROP TABLE IF EXISTS `cleaning_tasks`;

CREATE TABLE cleaning_tasks (
	id varchar(36) NOT NULL, 
	filename varchar(255) NOT NULL, 
	work_mode enum('rule','ocr','auto') NOT NULL, 
	enable_cleaning tinyint(1) NOT NULL, 
	enable_image_caption tinyint(1) NOT NULL, 
	status smallint NOT NULL, 
	progress smallint, 
	message text, 
	result_file_path text, 
	error_message text, 
	retry_count smallint, 
	max_retries smallint, 
	timeout_seconds int, 
	processing_node varchar(100), 
	created_at datetime, 
	started_at datetime, 
	completed_at datetime, 
	expires_at datetime NOT NULL, 
	PRIMARY KEY (id)
)

 ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='文件清洗任务表';

-- 创建索引: idx_status_created
CREATE INDEX idx_status_created ON cleaning_tasks (status, created_at);

-- 创建索引: idx_expires_at
CREATE INDEX idx_expires_at ON cleaning_tasks (expires_at);

-- 创建索引: idx_processing_node
CREATE INDEX idx_processing_node ON cleaning_tasks (processing_node, status);

SET FOREIGN_KEY_CHECKS = 1;
