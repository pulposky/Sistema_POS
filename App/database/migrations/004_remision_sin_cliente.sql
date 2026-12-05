-- =====================================================================
-- MIGRACIÓN 004 - REMISIÓN SIN CLIENTE
-- ------------------------------------------------------------
-- Antes, una remisión o venta "sin cliente" se guardaba con id_cliente = 1,
-- pero en la base compartida con la tienda ese cliente es una persona real.
-- Ahora se guarda NULL; venta ya lo permitía, remision no. Solo tabla del POS.
-- RE-EJECUTABLE.
-- =====================================================================

SET @db = DATABASE();

SET @sql = IF(
  (SELECT IS_NULLABLE FROM information_schema.COLUMNS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'remision' AND COLUMN_NAME = 'id_cliente') = 'NO',
  'ALTER TABLE `remision` MODIFY `id_cliente` INT NULL',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
