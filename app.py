import io
import zipfile
from datetime import datetime, date, timedelta
import pandas as pd
import streamlit as st
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

st.set_page_config(
    page_title="Generador de Quedan | Transportes CALPI",
    page_icon="📄",
    layout="wide"
)

EMPRESA_NOMBRE = "TRANSPORTES CALPI, S.A. DE C.V."
EMPRESA_DIRECCION = "8ª Porción Hacienda El Ángel, Polígono No. 9, Lote 8-B, Apopa, San Salvador."
EMPRESA_TELEFONO = "+503 2530-1300"

MESES_ES = {
    1: "enero", 2: "febrero", 3: "marzo", 4: "abril",
    5: "mayo", 6: "junio", 7: "julio", 8: "agosto",
    9: "septiembre", 10: "octubre", 11: "noviembre", 12: "diciembre"
}
DIAS_ES = {
    0: "lunes", 1: "martes", 2: "miércoles", 3: "jueves",
    4: "viernes", 5: "sábado", 6: "domingo"
}

def fecha_larga_es(fecha_val) -> str:
    if pd.isna(fecha_val):
        return "Fecha no definida"
    if isinstance(fecha_val, str):
        fecha_val = pd.to_datetime(fecha_val, dayfirst=True, errors="coerce")
    if pd.isna(fecha_val):
        return "Fecha no definida"
    dia_sem = DIAS_ES[fecha_val.weekday()]
    mes = MESES_ES[fecha_val.month]
    return f"{dia_sem}, {fecha_val.day} de {mes} de {fecha_val.year}"

def fecha_corta(fecha_val) -> str:
    if pd.isna(fecha_val):
        return ""
    if isinstance(fecha_val, str):
        fecha_val = pd.to_datetime(fecha_val, dayfirst=True, errors="coerce")
    if pd.isna(fecha_val):
        return ""
    return f"{fecha_val.day}/{fecha_val.month}/{fecha_val.year}"

def calcular_viernes_pago(fecha_venc) -> pd.Timestamp:
    if pd.isna(fecha_venc):
        return pd.NaT
    dias_hasta_viernes = (4 - fecha_venc.weekday()) % 7
    return fecha_venc + timedelta(days=dias_hasta_viernes)

def detectar_columnas(df: pd.DataFrame) -> dict:
    cols = {str(c).strip(): c for c in df.columns}

    def buscar(exactos, parciales):
        for ex in exactos:
            for c_clean, c_orig in cols.items():
                if c_clean.lower() == ex.lower():
                    return c_orig
        for p in parciales:
            for c_clean, c_orig in cols.items():
                if p.lower() in c_clean.lower():
                    return c_orig
        return None

    return {
        "reg_no": buscar(["Nº"], ["Nº"]),
        "tipo_doc": buscar(["Tipo de Documento"], ["Tipo de Documento"]),
        "cod_prov": buscar(["Nº proveedor", "Codigo de proveedor", "Código de proveedor"], ["proveedor"]),
        "nom_prov": buscar(["Proveedor", "Nombre de proveedor"], ["Proveedor"]),
        "factura": buscar(["Nº factura proveedor", "Factura (s) No"], ["factura", "documento"]),
        "importe_sin_iva": buscar(["Importe"], ["Importe"]),
        "importe_iva": buscar(["Importe IVA incl.", "Monto"], ["IVA incl", "Monto", "Importe"]),
        "importe_pendiente": buscar(["Importe pendiente"], ["pendiente"]),
        "fecha_reg": buscar(["Fecha registro"], ["registro"]),
        "fecha_fact": buscar(["Fecha emisión documento", "Fecha de Factura"], ["emisión", "emision", "Factura"]),
        "fecha_venc": buscar(["Fecha vencimiento", "Fecha de vencimiento"], ["vencimiento"]),
        "divisa": buscar(["Cód. divisa"], ["divisa"]),
    }

def dibujar_quedan_en_canvas(c: canvas.Canvas, grupo: dict, fecha_emision_str: str):
    width, height = letter
    margen_izq = 0.65 * inch
    margen_der = width - 0.65 * inch

    c.setFont("Helvetica-Bold", 11)
    c.drawString(margen_izq, height - 0.65 * inch, EMPRESA_NOMBRE)

    c.setFont("Helvetica", 10)
    c.drawString(margen_izq, height - 0.85 * inch, EMPRESA_DIRECCION)

    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(margen_der, height - 1.15 * inch, f"No.  {grupo['numero_quedan']}")

    c.setFont("Helvetica", 10)
    c.drawString(margen_izq, height - 1.45 * inch, f"No. Telefono:   {EMPRESA_TELEFONO}")

    y_cod = height - 1.85 * inch
    c.setFont("Helvetica", 10)
    c.drawString(margen_izq, y_cod, "Codigo Proveedor:")

    cod_txt = str(grupo["codigo_proveedor"]).strip()
    box_x = margen_izq + 2.35 * inch
    box_w = 0.85 * inch
    box_h = 0.24 * inch
    c.setFillColor(colors.HexColor("#92D050"))
    c.rect(box_x, y_cod - 0.06 * inch, box_w, box_h, stroke=0, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 10)
    c.drawCentredString(box_x + box_w / 2, y_cod, cod_txt)

    total_monto = grupo["total_monto"]
    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(margen_der - 1.15 * inch, y_cod, "Por:   $")
    c.drawRightString(margen_der, y_cod, f"{total_monto:,.2f}")

    y_favor = height - 2.22 * inch
    c.setFont("Helvetica", 10)
    c.drawString(margen_izq + 0.25 * inch, y_favor, "A Favor de:")

    y_prov = height - 2.42 * inch
    c.setFont("Helvetica", 10)
    nombre_prov = str(grupo["nombre_proveedor"]).strip()
    c.drawString(margen_izq + 0.25 * inch, y_prov, nombre_prov[:75])

    c.setLineWidth(1)
    c.line(margen_izq, y_prov - 0.06 * inch, margen_der - 1.1 * inch, y_prov - 0.06 * inch)

    y_leyenda = height - 2.75 * inch
    c.setFont("Helvetica", 10)
    c.drawString(margen_izq + 0.25 * inch, y_leyenda, "Quedan en nuestro poder para su revisión y pago:")

    filas_tabla = [["Factura (s) No.", "Monto", "Fecha Factura"]]
    for item in grupo["facturas"]:
        filas_tabla.append([
            str(item["factura"]).strip(),
            f"${item['monto']:,.2f}",
            fecha_corta(item["fecha_factura"])
        ])
    filas_tabla.append(["Total general", f"${total_monto:,.2f}", ""])

    col_widths = [3.15 * inch, 1.05 * inch, 1.25 * inch]
    tabla = Table(filas_tabla, colWidths=col_widths)

    estilo = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9E1F2")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9.2),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
        ("LINEABOVE", (0, 0), (-1, 0), 0.8, colors.HexColor("#8EA9DB")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#8EA9DB")),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#D9E1F2")),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.HexColor("#8EA9DB")),
        ("LINEBELOW", (0, -1), (-1, -1), 1.0, colors.HexColor("#8EA9DB")),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ])
    tabla.setStyle(estilo)

    _, h_tab = tabla.wrapOn(c, width, height)
    y_tabla = y_leyenda - 0.35 * inch - h_tab
    if y_tabla < 3.25 * inch:
        y_tabla = 3.25 * inch
    tabla.drawOn(c, margen_izq + 0.25 * inch, y_tabla)

    y_cancel = 2.95 * inch
    c.setFont("Helvetica", 10)
    c.drawString(margen_izq, y_cancel, "La (s) cual(es) sera(n) Cancelada(s) el dia:")
    c.drawRightString(margen_der - 0.25 * inch, y_cancel, grupo["fecha_pago_larga"])

    y_emision = 2.60 * inch
    c.drawString(margen_izq + 0.45 * inch, y_emision, fecha_emision_str)

    y_legal = 2.25 * inch
    c.setFont("Helvetica", 9.5)
    c.drawString(margen_izq + 0.25 * inch, y_legal, "ESTE DOCUMENTO PIERDE SU VALOR AL EFECTUARSE EL RESPECTIVO PAGO")

    y_hor_top = 1.80 * inch
    c.setFont("Helvetica", 9.5)
    c.drawString(margen_izq + 3.85 * inch, y_hor_top, "8:00 A.M. - 12:00 PM")

    y_hor_mid = 1.60 * inch
    c.drawString(margen_izq + 0.25 * inch, y_hor_mid, "Emision de Quedan: de Lunes a Jueves.")
    c.drawString(margen_izq + 2.95 * inch, y_hor_mid, "Hora:")
    c.drawString(margen_izq + 3.85 * inch, y_hor_mid, "1:00 P.M. - 5:00 P.M.")

    y_dia_pago = 1.38 * inch
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(margen_izq + 2.95 * inch, y_dia_pago, "Dia de Pago:")
    c.setFont("Helvetica", 9.5)
    c.drawString(margen_izq + 3.85 * inch, y_dia_pago, "únicamente los viernes.")

    y_sello = 0.85 * inch
    c.setFont("Helvetica", 10)
    c.drawCentredString(margen_izq + 3.4 * inch, y_sello, "Sello")

    y_linea_firma = 0.62 * inch
    c.line(margen_izq, y_linea_firma, margen_izq + 2.35 * inch, y_linea_firma)
    c.drawCentredString(margen_izq + 1.175 * inch, y_linea_firma - 0.16 * inch, "FIRMA")

def generar_pdf_unico(grupos: list, fecha_emision_str: str) -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    for g in grupos:
        dibujar_quedan_en_canvas(c, g, fecha_emision_str)
        c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.getvalue()

def generar_zip_individuales(grupos: list, fecha_emision_str: str) -> bytes:
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for g in grupos:
            pdf_bytes = generar_pdf_unico([g], fecha_emision_str)
            prov_limpio = "".join(
                ch for ch in str(g["nombre_proveedor"]) if ch.isalnum() or ch in (" ", "_")
            ).strip()
            prov_limpio = prov_limpio.replace(" ", "_")[:35]
            fecha_tag = g["fecha_corte_str"]
            nombre_archivo = f"{g['numero_quedan']}_{g['codigo_proveedor']}_{prov_limpio}_{fecha_tag}.pdf"
            zf.writestr(nombre_archivo, pdf_bytes)
    zip_buffer.seek(0)
    return zip_buffer.getvalue()

st.title("📄 Generador Automático de Quedan a Proveedores")
st.markdown(f"**{EMPRESA_NOMBRE}** | Integración directa con *Histórico facturas de compra* de Business Central 365")

with st.sidebar:
    st.header("⚙️ Configuración de Emisión")

    regla_fecha = st.radio(
        "Cálculo de Fecha de Cancelación:",
        options=[
            "Viernes de pago (según Fecha vencimiento)",
            "Fecha vencimiento exacta del sistema"
        ],
        index=0
    )

    solo_pendientes = st.checkbox(
        "Solo facturas con Importe pendiente > $0.00",
        value=True
    )

    usar_importe_pendiente = st.checkbox(
        "Usar columna 'Importe pendiente' como monto",
        value=True
    )

    correlativo_inicial = st.number_input(
        "Correlativo inicial de Quedan (QUE-XXXXXX):",
        min_value=1,
        value=8240,
        step=1
    )

    fecha_emision_input = st.date_input(
        "Fecha de emisión impresa en el documento:",
        value=date.today()
    )

archivo_subido = st.file_uploader(
    "Sube el archivo 'Histórico facturas de compra.xlsx' descargado de Business 365",
    type=["xlsx", "xls"]
)

if archivo_subido is not None:
    try:
        df_raw = pd.read_excel(archivo_subido)
        mapa = detectar_columnas(df_raw)

        faltantes = [
            k for k in ["cod_prov", "nom_prov", "factura", "fecha_fact", "fecha_venc"]
            if mapa[k] is None
        ]
        if faltantes:
            st.error(f"No se encontraron las columnas esperadas de Business 365: {faltantes}")
            st.stop()

        df = df_raw.copy()

        col_monto = (
            mapa["importe_pendiente"]
            if (usar_importe_pendiente and mapa["importe_pendiente"])
            else mapa["importe_iva"]
        )
        df["Monto_Final"] = pd.to_numeric(df[col_monto], errors="coerce").fillna(0.0)

        if solo_pendientes and mapa["importe_pendiente"]:
            df["Pendiente_Num"] = pd.to_numeric(df[mapa["importe_pendiente"]], errors="coerce").fillna(0.0)
            excluidas = int((df["Pendiente_Num"] <= 0).sum())
            df = df[df["Pendiente_Num"] > 0]
            if excluidas > 0:
                st.info(f"ℹ️ Se omitieron automáticamente **{excluidas}** factura(s) con importe pendiente en $0.00.")

        df["Fecha_Fact_Dt"] = pd.to_datetime(df[mapa["fecha_fact"]], errors="coerce")
        df["Fecha_Venc_Dt"] = pd.to_datetime(df[mapa["fecha_venc"]], errors="coerce")

        if regla_fecha == "Viernes de pago (según Fecha vencimiento)":
            df["Fecha_Pago_Calc"] = df["Fecha_Venc_Dt"].apply(calcular_viernes_pago)
        else:
            df["Fecha_Pago_Calc"] = df["Fecha_Venc_Dt"]

        df = df.sort_values(
            by=["Fecha_Pago_Calc", mapa["nom_prov"], "Fecha_Fact_Dt"],
            ascending=[True, True, True]
        )

        st.subheader("1. Filtros Previos a la Generación")
        col_f1, col_f2, col_f3 = st.columns(3)

        with col_f1:
            proveedores_unicos = sorted(df[mapa["nom_prov"]].dropna().unique().tolist())
            sel_prov = st.multiselect("Filtrar por Proveedor:", proveedores_unicos, placeholder="Todos los proveedores")

        with col_f2:
            fechas_pago_unicas = sorted(df["Fecha_Pago_Calc"].dropna().dt.strftime("%Y-%m-%d").unique().tolist())
            sel_fecha_pago = st.multiselect("Filtrar por Viernes de Pago / Corte:", fechas_pago_unicas, placeholder="Todas las fechas")

        with col_f3:
            if mapa["fecha_reg"]:
                fechas_reg_unicas = sorted(
                    pd.to_datetime(df[mapa["fecha_reg"]], errors="coerce").dropna().dt.strftime("%Y-%m-%d").unique().tolist()
                )
                sel_fecha_reg = st.multiselect("Filtrar por Fecha Registro (B365):", fechas_reg_unicas, placeholder="Todas las fechas")
            else:
                sel_fecha_reg = []

        if sel_prov:
            df = df[df[mapa["nom_prov"]].isin(sel_prov)]
        if sel_fecha_pago:
            df = df[df["Fecha_Pago_Calc"].dt.strftime("%Y-%m-%d").isin(sel_fecha_pago)]
        if sel_fecha_reg and mapa["fecha_reg"]:
            df = df[pd.to_datetime(df[mapa["fecha_reg"]], errors="coerce").dt.strftime("%Y-%m-%d").isin(sel_fecha_reg)]

        grupos_quedan = []
        contador = correlativo_inicial

        for (_, nom_p, f_pago), sub_df in df.groupby(
            [mapa["cod_prov"], mapa["nom_prov"], "Fecha_Pago_Calc"], dropna=False, sort=False
        ):
            cod_p = sub_df[mapa["cod_prov"]].iloc[0]
            num_q = f"QUE-{contador:06d}"
            contador += 1

            facturas_lista = []
            for _, row in sub_df.iterrows():
                facturas_lista.append({
                    "factura": row[mapa["factura"]],
                    "monto": float(row["Monto_Final"]),
                    "fecha_factura": row["Fecha_Fact_Dt"],
                    "fecha_vencimiento": row["Fecha_Venc_Dt"]
                })

            grupos_quedan.append({
                "numero_quedan": num_q,
                "codigo_proveedor": cod_p,
                "nombre_proveedor": nom_p,
                "fecha_pago_dt": f_pago,
                "fecha_pago_larga": fecha_larga_es(f_pago),
                "fecha_corte_str": f_pago.strftime("%Y%m%d") if pd.notna(f_pago) else "SIN_FECHA",
                "cantidad_facturas": len(facturas_lista),
                "total_monto": sum(f["monto"] for f in facturas_lista),
                "facturas": facturas_lista
            })

        m1, m2, m3 = st.columns(3)
        m1.metric("DTEs / Facturas incluidos", len(df))
        m2.metric("Quedan a emitir", len(grupos_quedan))
        m3.metric("Total Cuentas por Pagar", f"${sum(g['total_monto'] for g in grupos_quedan):,.2f}")

        resumen_df = pd.DataFrame([
            {
                "No. Quedan": g["numero_quedan"],
                "Código": g["codigo_proveedor"],
                "Proveedor": g["nombre_proveedor"],
                "Cant. DTEs": g["cantidad_facturas"],
                "Monto Quedan ($)": round(g["total_monto"], 2),
                "Fecha de Cancelación": g["fecha_pago_larga"]
            }
            for g in grupos_quedan
        ])
        st.dataframe(resumen_df, use_container_width=True, hide_index=True)

        st.subheader("2. Descargar Quedan Generados")
        fecha_emision_str = fecha_larga_es(pd.to_datetime(fecha_emision_input))

        col_d1, col_d2, col_d3 = st.columns(3)

        with col_d1:
            pdf_consolidado = generar_pdf_unico(grupos_quedan, fecha_emision_str)
            st.download_button(
                label="📥 PDF Único Multipágina (Impresión)",
                data=pdf_consolidado,
                file_name=f"Quedan_CALPI_Lote_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
                mime="application/pdf",
                use_container_width=True
            )

        with col_d2:
            zip_individual = generar_zip_individuales(grupos_quedan, fecha_emision_str)
            st.download_button(
                label="🗂️ ZIP Individuales (1 PDF por Quedan)",
                data=zip_individual,
                file_name=f"Quedan_Individuales_CALPI_{datetime.now().strftime('%Y%m%d')}.zip",
                mime="application/zip",
                use_container_width=True
            )

        with col_d3:
            detalle_rows = []
            for g in grupos_quedan:
                for f in g["facturas"]:
                    detalle_rows.append({
                        "No. Quedan": g["numero_quedan"],
                        "Código Proveedor": g["codigo_proveedor"],
                        "Proveedor": g["nombre_proveedor"],
                        "DTE / Factura": f["factura"],
                        "Fecha Factura": f["fecha_factura"].strftime("%Y-%m-%d") if pd.notna(f["fecha_factura"]) else "",
                        "Fecha Vencimiento": f["fecha_vencimiento"].strftime("%Y-%m-%d") if pd.notna(f["fecha_vencimiento"]) else "",
                        "Fecha Pago Programada": g["fecha_pago_dt"].strftime("%Y-%m-%d") if pd.notna(g["fecha_pago_dt"]) else "",
                        "Monto ($)": round(f["monto"], 2)
                    })
            detalle_df = pd.DataFrame(detalle_rows)

            excel_out = io.BytesIO()
            with pd.ExcelWriter(excel_out, engine="openpyxl") as writer:
                resumen_df.to_excel(writer, index=False, sheet_name="Resumen_Quedan")
                detalle_df.to_excel(writer, index=False, sheet_name="Detalle_DTEs")

            st.download_button(
                label="📊 Bitácora Excel (Resumen + Detalle)",
                data=excel_out.getvalue(),
                file_name=f"Bitacora_Quedan_CALPI_{datetime.now().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

    except Exception as e:
        st.error(f"Error al procesar el archivo de Business 365: {e}")
else:
    st.info("👆 Sube directamente el archivo Excel exportado desde Business Central 365 (`Histórico facturas de compra.xlsx`).")
