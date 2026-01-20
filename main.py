import flet as ft
import mysql.connector
from datetime import datetime

# --- CONFIGURACIÓN (IP DE TAILSCALE) ---
DB_CONFIG = {
    "host": "100.67.105.45", 
    "user": "root",
    "password": "", 
    "database": "cxc_frenos",
    "port": 3306
}

def conectar():
    return mysql.connector.connect(**DB_CONFIG)

def obtener_total():
    try:
        conn = conectar(); cursor = conn.cursor()
        cursor.execute("SELECT SUM(saldo_pendiente) FROM facturas WHERE estado != 'CANCELADA'")
        res = cursor.fetchone(); conn.close()
        return res[0] if res and res[0] else 0.0
    except: return 0.0

def buscar_clientes(filtro):
    try:
        conn = conectar(); cursor = conn.cursor()
        sql = "SELECT c.nombre, SUM(f.saldo_pendiente), c.cuenta_contable FROM facturas f JOIN clientes c ON f.cliente_cuenta = c.cuenta_contable WHERE f.estado != 'CANCELADA' AND (c.nombre LIKE %s OR c.cuenta_contable LIKE %s) GROUP BY c.nombre, c.cuenta_contable HAVING SUM(f.saldo_pendiente) > 1 ORDER BY 2 DESC"
        cursor.execute(sql, (f"%{filtro}%", f"%{filtro}%"))
        res = cursor.fetchall(); conn.close(); return res
    except: return []

def obtener_pendientes(cuenta):
    try:
        conn = conectar(); cursor = conn.cursor()
        cursor.execute("SELECT id, numero_factura, fecha_emision, saldo_pendiente, tienda FROM facturas WHERE cliente_cuenta=%s AND estado!='CANCELADA' AND saldo_pendiente > 0.1 ORDER BY fecha_emision ASC", (cuenta,))
        res = cursor.fetchall(); conn.close(); return res
    except: return []

def registrar_pago(cuenta, monto, ref, metodo, items):
    try:
        conn = conectar(); cursor = conn.cursor()
        cursor.execute("SELECT id FROM razones_sociales LIMIT 1"); rs_id = cursor.fetchone()[0]
        cursor.execute("INSERT INTO pagos (cliente_cuenta, razon_social_id, fecha_pago, monto_total, referencia, metodo_pago) VALUES (%s,%s,%s,%s,%s,%s)", (cuenta, rs_id, datetime.now(), monto, ref, metodo))
        pid = cursor.lastrowid
        for fid, abono in items:
            cursor.execute("UPDATE facturas SET saldo_pendiente = saldo_pendiente - %s WHERE id=%s", (abono, fid))
            cursor.execute("UPDATE facturas SET estado = CASE WHEN ABS(saldo_pendiente) < 0.1 THEN 'PAGADA' ELSE 'PENDIENTE' END WHERE id=%s", (fid,))
            cursor.execute("INSERT INTO detalle_pagos (pago_id, factura_id, monto_aplicado) VALUES (%s,%s,%s)", (pid, fid, abono))
        conn.commit(); conn.close(); return True, "Ok"
    except Exception as e: return False, str(e)

def main(page: ft.Page):
    page.title = "CXC App"; page.theme_mode = ft.ThemeMode.LIGHT; page.padding = 0; page.bgcolor = "#f2f2f2"
    sel_facs = {}

    def dash():
        page.clean(); tot = obtener_total()
        lv = ft.Column(scroll="auto", expand=True)
        def fill(e=None):
            lv.controls.clear(); data = buscar_clientes(txt.value if e else "")
            if not data: lv.controls.append(ft.Text("Sin conexión o datos", color="red"))
            for n, d, c in data:
                lv.controls.append(ft.Container(content=ft.Row([ft.Icon(ft.icons.PERSON, color="blue"), ft.Column([ft.Text(n[:20], weight="bold"), ft.Text(f"${d:,.2f}", color="red")], expand=True), ft.IconButton(ft.icons.PAYMENT, icon_color="green", on_click=lambda e,ct=c,nm=n: cobro(ct,nm))]), bgcolor="white", padding=10, border_radius=10, margin=5))
            page.update()
        txt = ft.TextField(hint_text="Buscar...", on_change=fill, bgcolor="white")
        page.add(ft.Column([ft.Container(content=ft.Column([ft.Text("Total Pendiente", color="white"), ft.Text(f"${tot:,.2f}", size=30, weight="bold", color="white")], horizontal_alignment="center"), bgcolor="#1565C0", padding=20), ft.Container(content=txt, padding=10), lv], expand=True)); fill()

    def cobro(cta, nom):
        page.clean(); sel_facs.clear(); rows = obtener_pendientes(cta)
        lbl = ft.Text("Total: $0.00", size=20, weight="bold", color="green")
        col = ft.Column(scroll="auto", expand=True)
        def calc(): lbl.value = f"Total: ${sum(sel_facs.values()):,.2f}"; page.update()
        def chk(e, i, s): 
            if e.control.value: sel_facs[i] = float(s)
            else: sel_facs.pop(i, None)
            calc()
        
        if not rows: col.controls.append(ft.Text("Sin deuda"))
        for i, n, f, s, t in rows: col.controls.append(ft.Container(content=ft.Row([ft.Checkbox(on_change=lambda e,id=i,sa=s: chk(e,id,sa)), ft.Column([ft.Text(f"Fac {n} (${s:,.2f})", weight="bold"), ft.Text(f"{f} | {t}", size=12)])]), bgcolor="white", padding=5, margin=2))
        
        met = ft.Dropdown(options=[ft.dropdown.Option(x) for x in ["Efectivo","Transferencia","Cheque"]], value="Transferencia", bgcolor="white")
        ref = ft.TextField(label="Ref/Nota", bgcolor="white")
        def pay(e):
            if not sel_facs: return
            ok, m = registrar_pago(cta, sum(sel_facs.values()), ref.value, met.value, list(sel_facs.items()))
            if ok: dash()
            else: page.snack_bar = ft.SnackBar(ft.Text(m)); page.snack_bar.open = True; page.update()

        page.add(ft.Column([ft.Container(content=ft.Text(f"Cobrar: {nom[:15]}", color="white", size=18), bgcolor="#1565C0", padding=15), ft.Container(content=lbl, padding=10), col, ft.Container(content=ft.Column([met, ref, ft.ElevatedButton("COBRAR", bgcolor="green", color="white", on_click=pay), ft.TextButton("Volver", on_click=lambda _: dash())]), padding=10)], expand=True))

    dash()

ft.app(target=main)