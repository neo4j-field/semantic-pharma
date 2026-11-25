SELECT material_id, count(*), sum(units), min(units), min(ship_dt), max(ship_dt) FROM whslr_ship GROUP BY 1 ORDER BY 1;
SELECT count(*), count(distinct ship_id), count(*)-count(units) nullu FROM whslr_ship;
SELECT dc_id, whslr_id, count(*) FROM whslr_ship GROUP BY all ORDER BY all;
SELECT * FROM whslr; SELECT * FROM dc;
SELECT count(*) FROM (SELECT dc_id, whslr_id, material_id, ship_dt, units, count(*) c FROM whslr_ship GROUP BY all HAVING c>1);
