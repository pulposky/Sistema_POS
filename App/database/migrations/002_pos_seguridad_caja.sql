-- =====================================================================
-- MIGRACIÓN 002 - SEGURIDAD, CAJA POR TURNO Y COTIZACIONES
-- Crea las tablas pos_* y agrega columnas NULL a venta. Es re-ejecutable
-- (CREATE TABLE IF NOT EXISTS + information_schema para las columnas).
-- =====================================================================

CREATE TABLE IF NOT EXISTS pos_config (
  clave VARCHAR(40) NOT NULL PRIMARY KEY,
  valor TEXT
);

CREATE TABLE IF NOT EXISTS pos_permisos (
  id_usuario INT NOT NULL,
  permiso VARCHAR(40) NOT NULL,
  tope DECIMAL(5,2) NULL,
  PRIMARY KEY (id_usuario, permiso)
);

CREATE TABLE IF NOT EXISTS pos_bitacora (
  id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  fecha DATETIME NOT NULL,
  id_usuario INT NOT NULL,
  id_autoriza INT NULL,
  accion VARCHAR(40) NOT NULL,
  detalle TEXT,
  motivo TEXT NULL
);

CREATE TABLE IF NOT EXISTS pos_bloqueo_login (
  usuario VARCHAR(100) NOT NULL PRIMARY KEY,
  intentos INT NOT NULL DEFAULT 0,
  bloqueado_hasta DATETIME NULL
);

CREATE TABLE IF NOT EXISTS pos_turno_caja (
  id_turno INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  id_usuario INT NOT NULL,
  apertura DATETIME NOT NULL,
  base_efectivo DECIMAL(12,2) NOT NULL,
  cierre DATETIME NULL,
  efectivo_contado DECIMAL(12,2) NULL,
  efectivo_esperado DECIMAL(12,2) NULL,
  diferencia DECIMAL(12,2) NULL,
  resumen_json TEXT NULL,
  estado ENUM('ABIERTO','CERRADO') NOT NULL DEFAULT 'ABIERTO',
  id_cierra INT NULL
);

CREATE TABLE IF NOT EXISTS pos_cotizacion (
  id_cotizacion INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  fecha DATETIME NOT NULL,
  id_cliente INT NOT NULL,
  id_usuario INT NOT NULL,
  total DECIMAL(12,2) NOT NULL,
  vigente_hasta DATE NOT NULL,
  estado ENUM('ABIERTA','CONVERTIDA','ANULADA') NOT NULL DEFAULT 'ABIERTA',
  id_venta INT NULL,
  notas TEXT NULL
);

CREATE TABLE IF NOT EXISTS pos_detalle_cotizacion (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  id_cotizacion INT NOT NULL,
  id_producto INT NOT NULL,
  cantidad DECIMAL(12,2) NOT NULL,
  factor DECIMAL(12,2) NOT NULL,
  presentacion VARCHAR(60) NULL,
  precio DECIMAL(12,2) NOT NULL,
  descuento DECIMAL(12,2) NOT NULL,
  subtotal DECIMAL(12,2) NOT NULL
);

SET @db = DATABASE();

SET @sql = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'venta' AND COLUMN_NAME = 'id_turno') = 0,
  'ALTER TABLE `venta` ADD COLUMN `id_turno` INT NULL',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'venta' AND COLUMN_NAME = 'pago_efectivo') = 0,
  'ALTER TABLE `venta` ADD COLUMN `pago_efectivo` DECIMAL(12,2) NULL',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'venta' AND COLUMN_NAME = 'pago_transferencia') = 0,
  'ALTER TABLE `venta` ADD COLUMN `pago_transferencia` DECIMAL(12,2) NULL',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'venta' AND COLUMN_NAME = 'anulada_en_turno') = 0,
  'ALTER TABLE `venta` ADD COLUMN `anulada_en_turno` INT NULL',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'venta' AND COLUMN_NAME = 'fecha_anulacion') = 0,
  'ALTER TABLE `venta` ADD COLUMN `fecha_anulacion` DATETIME NULL',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
