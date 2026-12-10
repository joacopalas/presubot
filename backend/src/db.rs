use anyhow::Result;
use rusqlite::Connection;
use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
pub struct BudgetItem {
    pub ref_id: String,
    pub table_name: String,
    pub record_type: String,
    pub denominacion: String,
    pub entidad: Option<String>,
    pub programa: Option<String>,
    pub fuente: Option<String>,
    pub page: Option<i64>,
    pub monto_c: i64,
    pub amount_label: String,
    pub distance: Option<f32>,
}

pub fn fetch_items(
    db_path: &str,
    refs: &[(String, String)],
) -> Result<Vec<BudgetItem>> {
    let conn = Connection::open(db_path)?;

    let mut items = Vec::new();

    let tables = [
        "form7_items",
        "form12_resumen",
        "gasto_jurisdiccion",
    ];

    for table in tables {
        let ids: Vec<String> = refs
            .iter()
            .filter(|(t, _)| t == table)
            .map(|(_, id)| id.clone())
            .collect();

        if ids.is_empty() {
            continue;
        }

        let placeholders = vec!["?"; ids.len()].join(",");

        match table {
            "form7_items" => {
                let sql = format!(
                    "
                    SELECT
                        id,
                        page,
                        entidad,
                        programa,
                        cat_programatica,
                        descripcion,
                        costo_c
                    FROM form7_items
                    WHERE id IN ({})
                    ",
                    placeholders
                );

                let mut stmt = conn.prepare(&sql)?;

                let rows = stmt.query_map(
                    rusqlite::params_from_iter(ids.iter().map(|s| s.as_str())),
                    |row| {
                        let programa: Option<String> = row.get(3)?;
                        let cat_programatica: Option<String> = row.get(4)?;

                        Ok(BudgetItem {
                            ref_id: row.get(0)?,
                            table_name: "form7_items".to_string(),
                            record_type: "form7_item".to_string(),
                            denominacion: row
                                .get::<_, Option<String>>(5)?
                                .unwrap_or_default(),
                            entidad: row.get(2)?,
                            programa: programa.or(cat_programatica),
                            fuente: None,
                            page: row.get(1)?,
                            monto_c: row.get::<_, Option<i64>>(6)?.unwrap_or(0),
                            amount_label: "costo_total".to_string(),
                            distance: None,
                        })
                    },
                )?;

                for row in rows {
                    items.push(row?);
                }
            }

            "form12_resumen" => {
                let sql = format!(
                    "
                    SELECT
                        id,
                        page,
                        entidad,
                        jurisdiccion,
                        fuente,
                        denominacion,
                        programado_2027_c
                    FROM form12_resumen
                    WHERE is_total = 0 AND id IN ({})
                    ",
                    placeholders
                );

                let mut stmt = conn.prepare(&sql)?;

                let rows = stmt.query_map(
                    rusqlite::params_from_iter(ids.iter().map(|s| s.as_str())),
                    |row| {
                        Ok(BudgetItem {
                            ref_id: row.get(0)?,
                            table_name: "form12_resumen".to_string(),
                            record_type: "form12_item".to_string(),
                            denominacion: row
                                .get::<_, Option<String>>(5)?
                                .unwrap_or_default(),
                            entidad: row.get(2)?,
                            programa: row.get(3)?,
                            fuente: row.get(4)?,
                            page: row.get(1)?,
                            monto_c: row.get::<_, Option<i64>>(6)?.unwrap_or(0),
                            amount_label: "programado_2027".to_string(),
                            distance: None,
                        })
                    },
                )?;

                for row in rows {
                    items.push(row?);
                }
            }

            "gasto_jurisdiccion" => {
                let sql = format!(
                    "
                    SELECT
                        id,
                        page,
                        entidad,
                        jurisdiccion,
                        programa,
                        fuente,
                        codigo,
                        denominacion,
                        credito_original_c
                    FROM gasto_jurisdiccion
                    WHERE is_total = 0 AND id IN ({})
                    ",
                    placeholders
                );

                let mut stmt = conn.prepare(&sql)?;

                let rows = stmt.query_map(
                    rusqlite::params_from_iter(ids.iter().map(|s| s.as_str())),
                    |row| {
                        let codigo: Option<String> = row.get(6)?;
                        let denom: String = row
                            .get::<_, Option<String>>(7)?
                            .unwrap_or_default();

                        let denominacion = if let Some(c) = codigo {
                            format!("{} - {}", c, denom)
                        } else {
                            denom
                        };

                        let jurisdiccion: Option<String> = row.get(3)?;
                        let programa: Option<String> = row.get(4)?;

                        Ok(BudgetItem {
                            ref_id: row.get(0)?,
                            table_name: "gasto_jurisdiccion".to_string(),
                            record_type: "gasto_objeto".to_string(),
                            denominacion,
                            entidad: row.get(2)?,
                            programa: programa.or(jurisdiccion),
                            fuente: row.get(5)?,
                            page: row.get(1)?,
                            monto_c: row.get::<_, Option<i64>>(8)?.unwrap_or(0),
                            amount_label: "credito_original".to_string(),
                            distance: None,
                        })
                    },
                )?;

                for row in rows {
                    items.push(row?);
                }
            }

            _ => {}
        }
    }

    Ok(items)
}