-- =====================================================================
-- MIGRACIÓN 003 - ÍNDICES PARA LISTAS Y CIERRES RÁPIDOS
-- ------------------------------------------------------------
-- Facturas pide los documentos más recientes (ORDER BY fecha DESC LIMIT)
-- y filtra por rango de fechas; el cierre de caja busca las ventas de un turno.
-- Con estos índices no recorre la tabla entera.
-- Solo toca tablas del POS (venta, compras, remision). RE-EJECUTABLE.
-- =====================================================================

SET @db = DATABASE();

SET @sql = IF(
  (SELECT COUNT(*) FROM information_schema.STATISTICS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'venta' AND INDEX_NAME = 'idx_venta_fecha') = 0,
  'CREATE INDEX `idx_venta_fecha` ON `venta`(`fecha`)',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql = IF(
  (SELECT COUNT(*) FROM information_schema.STATISTICS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'compras' AND INDEX_NAME = 'idx_compras_fecha') = 0,
  'CREATE INDEX `idx_compras_fecha` ON `compras`(`fecha`)',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql = IF(
  (SELECT COUNT(*) FROM information_schema.STATISTICS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'remision' AND INDEX_NAME = 'idx_remision_fecha') = 0,
  'CREATE INDEX `idx_remision_fecha` ON `remision`(`fecha`)',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql = IF(
  (SELECT COUNT(*) FROM information_schema.STATISTICS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'venta' AND INDEX_NAME = 'idx_venta_id_turno') = 0,
  'CREATE INDEX `idx_venta_id_turno` ON `venta`(`id_turno`)',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql = IF(
  (SELECT COUNT(*) FROM information_schema.STATISTICS
   WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'venta' AND INDEX_NAME = 'idx_venta_anulada_en_turno') = 0,
  'CREATE INDEX `idx_venta_anulada_en_turno` ON `venta`(`anulada_en_turno`)',
  'SELECT 0'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
