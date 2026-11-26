import io
import zipfile
from datetime import datetime, date
import pandas as pd
import streamlit as st
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

# Configuración de página
st.set_page_config(
    page_title="Generador de Quedan | Transportes CALPI",
    page_icon="📄",
    layout="wide"
)

# --- DATOS FIJOS DE LA EMPRESA (SEGÚN PLANTILLA OFICIAL) ---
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
    """Convierte fecha a formato: 'viernes, 4 de julio de 2025'"""
    if pd.isna(fecha_val):
        return "Fecha no definida"
    if isinstance(fecha_val, str):
        fecha_val = pd.to_datetime(fecha_val, dayfirst=True)
    dia_sem = DIAS_ES[fecha_val.weekday()]
    mes = MESES_ES[fecha_val.month]
    return f"{dia_sem}, {fecha_val.day} de {mes} de {fecha_val.year}"

def fecha_corta(fecha_val) -> str:
    """Convierte fecha a formato D/M/YYYY como en la plantilla."""
    if pd.isna(fecha_val):
        return ""
    if isinstance(fecha_val, str):
        fecha_val = pd.to_datetime(fecha_val, dayfirst=True)
    return f"{fecha_val.day}/{fecha_val.month}/{fecha_val.year}"

def detectar_columnas(df: pd.DataFrame) -> dict:
    """Mapea automáticamente las columnas del Excel de Business 365."""
    cols = {c.strip(): c for c in df.columns}
    
    def buscar(patrones):
        for p in patrones:
            for c_clean, c_orig in cols.items():
                if p.lower() in c_clean.lower():
                    return c_orig
        return None

    return {
        "correlativo": buscar(["Correlativo"]),
        "num_quedan": buscar(["Numero de Quedan", "Número de Quedan"]),
        "cod_prov": buscar(["Codigo de proveedor", "Código de proveedor", "Cod"]),
        "nrc": buscar(["NRC"]),
        "nom_prov": buscar(["Nombre de proveedor", "Proveedor"]),
        "fecha_quedan": buscar(["Fecha de Quedan"]),
        "dias_credito": buscar(["Dias Credito", "Días Crédito"]),
        "fecha_venc": buscar(["Fecha de vencimiento", "Vencimiento"]),
        "fecha_pago": buscar(["Fecha de pago", "Pago"]),
        "factura": buscar(["Factura", "DTE", "Documento"]),
        "monto": buscar(["Monto", "Importe", "Total"]),
        "fecha_fact": buscar(["Fecha de Factura", "Fecha Factura"]),
    }

def dibujar_quedan_en_canvas(c: canvas.Canvas, grupo: dict, fecha_emision_str: str):
    """Dibuja una página tamaño Carta replicando el diseño oficial de Transportes CALPI."""
    width, height = letter  # 612 x 792 pts
    margen_izq = 0.65 * inch
    margen_der = width - 0.65 * inch

    # 1. Encabezado Empresa
    c.setFont("Helvetica-Bold", 11)
    c.drawString(margen_izq, height - 0.65 * inch, EMPRESA_NOMBRE)
    
    c.setFont("Helvetica", 10)
    c.drawString(margen_izq, height - 0.85 * inch, EMPRESA_DIRECCION)

    # 2. Número de Quedan (Derecha)
    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(margen_der, height - 1.15 * inch, f"No.  {grupo['numero_quedan']}")

    # 3. Teléfono
    c.setFont("Helvetica", 10)
    c.drawString(margen_izq, height - 1.45 * inch, f"No. Telefono:   {EMPRESA_TELEFONO}")

    # 4. Código Proveedor (con resaltado verde suave como en plantilla) y Monto Total
    y_cod = height - 1.85 * inch
    c.setFont("Helvetica", 10)
    c.drawString(margen_izq, y_cod, "Codigo Proveedor:")

    cod_txt = str(grupo["codigo_proveedor"]).strip()
    box_x = margen_izq + 2.35 * inch
    box_w = 0.85 * inch
    box_h = 0.24 * inch
    c.setFillColor(colors.HexColor("#92D050"))  # Verde institucional de plantilla
    c.rect(box_x, y_cod - 0.06 * inch, box_w, box_h, stroke=0, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 10)
    c.drawCentredString(box_x + box_w / 2, y_cod, cod_txt)

    # Monto Total a la derecha ("Por: $ 711.90")
    total_monto = grupo["total_monto"]
    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(margen_der - 1.15 * inch, y_cod, "Por:   $")
    c.drawRightString(margen_der, y_cod, f"{total_monto:,.2f}")

    # 5. Bloque "A Favor de:"
    y_favor = height - 2.22 * inch
    c.setFont("Helvetica", 10)
    c.drawString(margen_izq + 0.25 * inch, y_favor, "A Favor de:")
    
    y_prov = height - 2.42 * inch
    c.setFont("Helvetica", 10)
    nombre_prov = str(grupo["nombre_proveedor"]).strip()
    nrc_prov = str(grupo.get("nrc", "")).strip()
    texto_prov = f"{nombre_prov}   (NRC: {nrc_prov})" if nrc_prov and nrc_prov != "nan" else nombre_prov
    c.drawString(margen_izq + 0.25 * inch, y_prov, texto_prov[:78])

    # Línea divisoria debajo del proveedor
    c.setLineWidth(1)
    c.line(margen_izq, y_prov - 0.06 * inch, margen_der - 1.1 * inch, y_prov - 0.06 * inch)

    # 6. Leyenda de recepción
    y_leyenda = height - 2.75 * inch
    c.setFont("Helvetica", 10)
    c.drawString(margen_izq + 0.25 * inch, y_leyenda, "Quedan en nuestro poder para su revisión y pago:")

    # 7. Tabla de Facturas / DTEs
    filas_tabla = [["Factura (s) No.", "Monto", "Fecha Factura"]]
    for item in grupo["facturas"]:
        filas_tabla.append([
            str(item["factura"]).strip(),
            f"${item['monto']:,.2f}",
            fecha_corta(item["fecha_factura"])
        ])
    filas_tabla.append(["Total general", f"${total_monto:,.2f}", ""])

    col_widths = [3.1 * inch, 1.05 * inch, 1.25 * inch]
    tabla = Table(filas_tabla, colWidths=col_widths)

    estilo = TableStyle([
        # Encabezado azul claro estilo Excel
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9E1F2")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
        ("LINEABOVE", (0, 0), (-1, 0), 0.8, colors.HexColor("#8EA9DB")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#8EA9DB")),
        # Fila Total General
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#D9E1F2")),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.HexColor("#8EA9DB")),
        ("LINEBELOW", (0, -1), (-1, -1), 1.0, colors.HexColor("#8EA9DB")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ])
    tabla.setStyle(estilo)

    w_tab, h_tab = tabla.wrapOn(c, width, height)
    y_tabla = y_leyenda - 0.35 * inch - h_tab
    # Si hay muchas facturas y baja mucho, ajustamos dinámicamente
    if y_tabla < 3.3 * inch:
        y_tabla = 3.3 * inch
    tabla.drawOn(c, margen_izq + 0.25 * inch, y_tabla)

    # 8. Bloque Inferior: Fecha de Cancelación, Fecha de Emisión y Cláusula Legal
    y_cancel = 2.95 * inch
    c.setFont("Helvetica", 10)
    c.drawString(margen_izq, y_cancel, "La (s) cual(es) sera(n) Cancelada(s) el dia:")
    c.drawRightString(margen_der - 0.25 * inch, y_cancel, grupo["fecha_pago_larga"])

    # Fecha de emisión del Quedan
    y_emision = 2.60 * inch
    c.drawString(margen_izq + 0.45 * inch, y_emision, fecha_emision_str)

    # Cláusula legal
    y_legal = 2.25 * inch
    c.setFont("Helvetica", 9.5)
    c.drawString(margen_izq + 0.25 * inch, y_legal, "ESTE DOCUMENTO PIERDE SU VALOR AL EFECTUARSE EL RESPECTIVO PAGO")

    # 9. Horarios y Políticas de Atención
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

    # 10. Firma y Sello
    y_sello = 0.85 * inch
    c.setFont("Helvetica", 10)
    c.drawCentredString(margen_izq + 3.4 * inch, y_sello, "Sello")

    y_linea_firma = 0.62 * inch
    c.line(margen_izq, y_linea_firma, margen_izq + 2.35 * inch, y_linea_firma)
    c.drawCentredString(margen_izq + 1.175 * inch, y_linea_firma - 0.16 * inch, "FIRMA")

def generar_pdf_unico(grupos: list, fecha_emision_str: str) -> bytes:
    """Genera un único PDF multipágina (1 página por Quedan)."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    for g in grupos:
        dibujar_quedan_en_canvas(c, g, fecha_emision_str)
        c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.getvalue()

def generar_zip_individuales(grupos: list, fecha_emision_str: str) -> bytes:
    """Genera un archivo ZIP con un PDF independiente por cada Quedan/Proveedor."""
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for g in grupos:
            pdf_bytes = generar_pdf_unico([g], fecha_emision_str)
            prov_limpio = "".join(ch for ch in g["nombre_proveedor"] if ch.isalnum() or ch in (" ", "_")).strip()
            prov_limpio = prov_limpio.replace(" ", "_")[:35]
            fecha_tag = g["fecha_corte_str"]
            nombre_archivo = f"{g['numero_quedan']}_{g['codigo_proveedor']}_{prov_limpio}_{fecha_tag}.pdf"
            zf.writestr(nombre_archivo, pdf_bytes)
    zip_buffer.seek(0)
    return zip_buffer.getvalue()

# --- INTERFAZ DE USUARIO STREAMLIT ---
st.title("📄 Automatización de Quedan a Proveedores")
st.markdown(f"**{EMPRESA_NOMBRE}** | Generación masiva desde base de compras Business Central 365")

with st.sidebar:
    st.header("⚙️ Parámetros de Emisión")
    criterio_agrupacion = st.radio(
        "Delimitar Quedan por Proveedor según:",
        options=[
            "Proveedor + Fecha de pago",
            "Proveedor + Fecha de vencimiento",
            "Número de Quedan existente en Excel"
        ],
        index=0,
        help="Si un proveedor tiene varias facturas con la misma fecha de pago (o vencimiento), se consolidan en un solo Quedan."
    )
    
    usar_correlativo_excel = st.checkbox(
        "Conservar 'Numero de Quedan' del Excel (si existe)",
        value=True
    )
    correlativo_inicial = st.number_input(
        "Correlativo inicial (si se autogenera):",
        min_value=1,
        value=8240,
        step=1
    )
    fecha_emision_input = st.date_input(
        "Fecha de emisión impresa en el Quedan:",
        value=date.today()
    )

archivo_subido = st.file_uploader(
    "Sube tu base de datos de compras (Excel .xlsx exportado de Business 365)",
    type=["xlsx", "xls"]
)

if archivo_subido is not None:
    try:
        df_raw = pd.read_excel(archivo_subido)
        mapa = detectar_columnas(df_raw)

        # Validar columnas mínimas requeridas
        faltantes = [k for k in ["cod_prov", "nom_prov", "factura", "monto", "fecha_fact"] if mapa[k] is None]
        if faltantes:
            st.error(f"No se detectaron las siguientes columnas obligatorias en el Excel: {faltantes}")
            st.stop()

        df = df_raw.copy()
        df["Monto_Num"] = pd.to_numeric(df[mapa["monto"]], errors="coerce").fillna(0.0)
        df["Fecha_Fact_Dt"] = pd.to_datetime(df[mapa["fecha_fact"]], errors="coerce")
        df["Fecha_Venc_Dt"] = pd.to_datetime(df[mapa["fecha_venc"]], errors="coerce") if mapa["fecha_venc"] else pd.NaT
        df["Fecha_Pago_Dt"] = pd.to_datetime(df[mapa["fecha_pago"]], errors="coerce") if mapa["fecha_pago"] else df["Fecha_Venc_Dt"]

        # Definir clave de delimitación
        if criterio_agrupacion == "Proveedor + Fecha de pago":
            df["Fecha_Corte"] = df["Fecha_Pago_Dt"]
            cols_grupo = [mapa["cod_prov"], mapa["nom_prov"], "Fecha_Corte"]
        elif criterio_agrupacion == "Proveedor + Fecha de vencimiento":
            df["Fecha_Corte"] = df["Fecha_Venc_Dt"]
            cols_grupo = [mapa["cod_prov"], mapa["nom_prov"], "Fecha_Corte"]
        else:
            if mapa["num_quedan"] is None:
                st.warning("El archivo no tiene columna 'Numero de Quedan'. Se usará Proveedor + Fecha de pago.")
                df["Fecha_Corte"] = df["Fecha_Pago_Dt"]
                cols_grupo = [mapa["cod_prov"], mapa["nom_prov"], "Fecha_Corte"]
            else:
                df["Fecha_Corte"] = df["Fecha_Pago_Dt"]
                cols_grupo = [mapa["num_quedan"], mapa["cod_prov"], mapa["nom_prov"]]

        # Filtros interactivos previos a generar
        st.subheader("1. Vista Previa y Filtros de la Base")
        col_f1, col_f2 = st.columns(2)
        proveedores_unicos = sorted(df[mapa["nom_prov"]].dropna().unique().tolist())
        with col_f1:
            sel_prov = st.multiselect("Filtrar por Proveedor (vacío = todos):", proveedores_unicos)
        with col_f2:
            fechas_unicas = sorted(df["Fecha_Corte"].dropna().dt.strftime("%Y-%m-%d").unique().tolist())
            sel_fecha = st.multiselect("Filtrar por Fecha de Pago / Corte (vacío = todas):", fechas_unicas)

        if sel_prov:
            df = df[df[mapa["nom_prov"]].isin(sel_prov)]
        if sel_fecha:
            df = df[df["Fecha_Corte"].dt.strftime("%Y-%m-%d").isin(sel_fecha)]

        # Agrupar registros para construir cada Quedan
        grupos_quedan = []
        contador = correlativo_inicial

        for keys, sub_df in df.groupby(cols_grupo, dropna=False, sort=False):
            cod_prov = sub_df[mapa["cod_prov"]].iloc[0]
            nom_prov = sub_df[mapa["nom_prov"]].iloc[0]
            nrc_prov = sub_df[mapa["nrc"]].iloc[0] if mapa["nrc"] else ""
            
            # Determinar número de Quedan
            if usar_correlativo_excel and mapa["num_quedan"] and pd.notna(sub_df[mapa["num_quedan"]].iloc[0]):
                num_q = str(sub_df[mapa["num_quedan"]].iloc[0]).strip()
            else:
                num_q = f"QUE-{contador:06d}"
                contador += 1

            fecha_pago_dt = sub_df["Fecha_Pago_Dt"].max() if pd.notna(sub_df["Fecha_Pago_Dt"].max()) else sub_df["Fecha_Corte"].max()
            
            facturas_lista = []
            for _, row in sub_df.iterrows():
                facturas_lista.append({
                    "factura": row[mapa["factura"]],
                    "monto": float(row["Monto_Num"]),
                    "fecha_factura": row["Fecha_Fact_Dt"]
                })

            grupos_quedan.append({
                "numero_quedan": num_q,
                "codigo_proveedor": cod_prov,
                "nombre_proveedor": nom_prov,
                "nrc": nrc_prov,
                "fecha_pago_larga": fecha_larga_es(fecha_pago_dt),
                "fecha_corte_str": fecha_pago_dt.strftime("%Y%m%d") if pd.notna(fecha_pago_dt) else "SIN_FECHA",
                "cantidad_facturas": len(facturas_lista),
                "total_monto": sum(f["monto"] for f in facturas_lista),
                "facturas": facturas_lista
            })

        # Métricas resumen
        m1, m2, m3 = st.columns(3)
        m1.metric("Facturas / DTEs procesados", len(df))
        m2.metric("Documentos Quedan a generar", len(grupos_quedan))
        m3.metric("Monto Total Consolidado", f"${sum(g['total_monto'] for g in grupos_quedan):,.2f}")

        # Tabla resumen de Quedan generados
        resumen_df = pd.DataFrame([
            {
                "No. Quedan": g["numero_quedan"],
                "Código": g["codigo_proveedor"],
                "Proveedor": g["nombre_proveedor"],
                "Cant. Facturas": g["cantidad_facturas"],
                "Monto Total ($)": round(g["total_monto"], 2),
                "Fecha de Cancelación": g["fecha_pago_larga"]
            }
            for g in grupos_quedan
        ])
        st.dataframe(resumen_df, use_container_width=True, hide_index=True)

        # Descargas
        st.subheader("2. Descargar Documentos Oficiales")
        fecha_emision_str = fecha_larga_es(pd.to_datetime(fecha_emision_input))

        col_d1, col_d2, col_d3 = st.columns(3)
        
        with col_d1:
            pdf_consolidado = generar_pdf_unico(grupos_quedan, fecha_emision_str)
            st.download_button(
                label="📥 Descargar PDF Único (Listo para Imprimir)",
                data=pdf_consolidado,
                file_name=f"Quedan_CALPI_Lote_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
                mime="application/pdf",
                use_container_width=True
            )

        with col_d2:
            zip_individual = generar_zip_individuales(grupos_quedan, fecha_emision_str)
            st.download_button(
                label="🗂️ Descargar ZIP (1 PDF por Proveedor/Quedan)",
                data=zip_individual,
                file_name=f"Quedan_Individuales_CALPI_{datetime.now().strftime('%Y%m%d')}.zip",
                mime="application/zip",
                use_container_width=True
            )

        with col_d3:
            excel_out = io.BytesIO()
            with pd.ExcelWriter(excel_out, engine="openpyxl") as writer:
                resumen_df.to_excel(writer, index=False, sheet_name="Resumen_Quedan")
            st.download_button(
                label="📊 Descargar Bitácora de Control (.xlsx)",
                data=excel_out.getvalue(),
                file_name=f"Bitacora_Quedan_{datetime.now().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

    except Exception as e:
        st.error(f"Ocurrió un error al procesar el archivo: {e}")
else:
    st.info("👆 Carga el archivo Excel de compras de Business Central 365 para generar los Quedan automáticamente.")