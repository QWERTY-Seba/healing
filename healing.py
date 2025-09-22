import numpy as np
import cv2
import time
import keyboard
import win32gui
import win32ui
from ctypes import windll

# ---------- CONFIGURACIÓN ----------
KEY_TO_PRESS = '2'
CHECK_INTERVAL = 0.1
UMBRAL_VERDE = 0.8
BLOQUE_CRITICO = 0.8
BLOQUE_OBJETIVO = 0.9
PIXEL_BLOCKS = 10
DEBUG_IMAGE_PATH_FULL = "debug_completa.png"
PUNTO_INICIO = (2348, 993)
PUNTO_FIN = (2538, 988)
VENTANA_OBJETIVO = "Rust"
# -----------------------------------

import time
import threading
import tkinter as tk

CHECK_INTERVAL_MIN = 0.005#0.035
CHECK_INTERVAL_MAX = 0.25
ACELERA_INTERVALO = 0.02
REDUCE_INTERVALO = 0.001
OVERLAY_UPDATE_MS = 1000
intervalo = CHECK_INTERVAL_MAX
estado_actual = None
cantidad_sin_barra = 0


bloque_critico = int(BLOQUE_CRITICO * PIXEL_BLOCKS)
bloque_objetivo = int(BLOQUE_OBJETIVO * PIXEL_BLOCKS)

import threading
import tkinter as tk

clicks_realizados = 0



def actualizar_overlay(label):
    global clicks_realizados
    global intervalo
    global estado_actual
    global cantidad_sin_barra
    #TALVEZ NO ES CORRECTO UTILIZAR EL CPS
    label.config(text=f"{clicks_realizados / (OVERLAY_UPDATE_MS / 1000) } CPS I: {intervalo:.3f} E: {estado_actual} SB: {cantidad_sin_barra}")
    label.after(OVERLAY_UPDATE_MS, actualizar_overlay, label)
    clicks_realizados = 0
    cantidad_sin_barra = 0

def iniciar_overlay():
    root = tk.Tk()
    root.attributes('-topmost', True)
    root.overrideredirect(True)
    root.geometry("+{}+{}".format(int(root.winfo_screenwidth() / 2 - 50), root.winfo_screenheight() - 100))

    label = tk.Label(root, text="0 CPS", font=("Arial", 14), bg="black", fg="white")
    label.pack()

    actualizar_overlay(label)
    root.mainloop()


def rust_tiene_focus():
    hwnd = win32gui.GetForegroundWindow()
    titulo = win32gui.GetWindowText(hwnd)
    return titulo.strip() == VENTANA_OBJETIVO

def obtener_hwnd_rust():
    def enum_callback(hwnd, resultado):
        titulo = win32gui.GetWindowText(hwnd)
        if titulo.strip() == VENTANA_OBJETIVO:
            resultado.append(hwnd)
    resultado = []
    win32gui.EnumWindows(enum_callback, resultado)
    return resultado[0] if resultado else None

def capturar_region(hwnd, x1, y1, x2, y2):
    # Coordenadas de la ventana de Rust
    left, top, _, _ = win32gui.GetWindowRect(hwnd)

    # Calcular región relativa a la ventana
    x_min = min(x1, x2)
    x_max = max(x1, x2)
    y_min = min(y1, y2)
    y_max = max(y1, y2)

    width = x_max - x_min
    height = y_max - y_min

    # Convertir a coordenadas relativas DENTRO de la ventana
    x_rel = x_min - left
    y_rel = y_min - top

    # Capturar ventana completa (igual que capturar_ventana_completa)
    hwndDC = win32gui.GetWindowDC(hwnd)
    mfcDC = win32ui.CreateDCFromHandle(hwndDC)
    saveDC = mfcDC.CreateCompatibleDC()
    saveBitmap = win32ui.CreateBitmap()

    full_width = win32gui.GetWindowRect(hwnd)[2] - left
    full_height = win32gui.GetWindowRect(hwnd)[3] - top

    saveBitmap.CreateCompatibleBitmap(mfcDC, full_width, full_height)
    saveDC.SelectObject(saveBitmap)

    windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 3)
    img = saveBitmap.GetBitmapBits(True)
    img = np.frombuffer(img, dtype='uint8').reshape((full_height, full_width, 4))[:, :, :3]

    # Recortar la subimagen deseada dentro del frame completo
    sub_img = img[y_rel:y_rel+height, x_rel:x_rel+width]

    # Liberar recursos
    win32gui.DeleteObject(saveBitmap.GetHandle())
    saveDC.DeleteDC()
    mfcDC.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwndDC)

    return sub_img

def capturar_ventana_completa(hwnd):
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width = right - left
    height = bottom - top

    hwndDC = win32gui.GetWindowDC(hwnd)
    mfcDC = win32ui.CreateDCFromHandle(hwndDC)
    saveDC = mfcDC.CreateCompatibleDC()
    saveBitmap = win32ui.CreateBitmap()
    saveBitmap.CreateCompatibleBitmap(mfcDC, width, height)
    saveDC.SelectObject(saveBitmap)

    windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 3)

    img = saveBitmap.GetBitmapBits(True)
    img = np.frombuffer(img, dtype='uint8').reshape((height, width, 4))[:, :, :3]

    win32gui.DeleteObject(saveBitmap.GetHandle())
    saveDC.DeleteDC()
    mfcDC.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwndDC)

    return img, left, top





def evaluar_bloque_vida(img_barra, idx_bloque, bloques_totales=PIXEL_BLOCKS, umbral_verde=UMBRAL_VERDE, debug=False):
    """
    Evalúa si el bloque i representa una proporción suficientemente alta de verde (vida).
    """
    height, width, _ = img_barra.shape
    ancho_bloque = width // bloques_totales

    
    inicio_x = 0
    fin_x = 2
    if idx_bloque != 0:
        inicio_x = idx_bloque * ancho_bloque - 2
        fin_x = idx_bloque * ancho_bloque + 2

    bloque = img_barra[:, inicio_x:fin_x]
    b, g, r = bloque[:, :, 0], bloque[:, :, 1], bloque[:, :, 2]
    
    diff_rg = np.abs(r - g)
    diff_gb = np.abs(g - b)

    # Condiciones
    cond1 = diff_gb >= 2 * diff_rg
    cond2 = (diff_gb >= 60) & (diff_gb <= 140)
    cond3 = (diff_rg >= 10) & (diff_rg <= 60)
    cond4 = (g < r) & (r < b)
    cond5 = (g >= 50) & (g <= 163)
    cond6 = (r >= 98) & (r <= 180)
    cond7 = (b >= 158) & (b <= 235)
    #cond1 & cond2 & cond3 & 
    mask =  cond4 & cond5 & cond6 & cond7
    verde = np.count_nonzero(mask)
    total = bloque.shape[0] * bloque.shape[1]

    proporcion = verde / total
    if not proporcion >= umbral_verde and idx_bloque == 0:
        with open("test_res_np.txt", 'a+') as f:
            f.write(str(bloque.tolist()))
            f.write("\n")
            f.write(str(verde))
            f.write("\n----")
            
    return proporcion >= umbral_verde, proporcion



def marcar_zona_barra(img, left, top, punto1, punto2):
    img = img.copy()
    x1, y1 = punto1
    x2, y2 = punto2
    x1_rel = x1 - left
    x2_rel = x2 - left
    y1_rel = y1 - top
    y2_rel = y2 - top
    cv2.rectangle(img, (x1_rel, y1_rel), (x2_rel, y2_rel), (0, 0, 255), 2)
    cv2.putText(img, "Zona barra", (x1_rel, y1_rel - 5),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
    cv2.imwrite(DEBUG_IMAGE_PATH_FULL, img)
    print(f"[DEBUG] Imagen guardada: {DEBUG_IMAGE_PATH_FULL}")

def esperar_focus():
    print("[INFO] Esperando que Rust tenga el foco...")
    while not rust_tiene_focus():
        time.sleep(0.2)
    print("[INFO] Rust tiene el foco. Continuando...")

def main_viejo():
    hwnd = obtener_hwnd_rust()
    if not hwnd:
        print("❌ No se encontró una ventana exactamente llamada 'Rust'.")
        return

    esperar_focus()
    img_full, left, top = capturar_ventana_completa(hwnd)
    marcar_zona_barra(img_full, left, top, PUNTO_INICIO, PUNTO_FIN)

    print("✅ Iniciando monitoreo de salud...")

    while True:
        if not rust_tiene_focus():
            time.sleep(CHECK_INTERVAL)
            continue

        try:
            img_barra = capturar_region(hwnd, *PUNTO_INICIO, *PUNTO_FIN)

            inicio_barra_valida, proporcion_verde_inicio = evaluar_bloque_vida(img_barra, 0)

            vida_por_debajo_objetivo, proporcion_verde_objetivo = evaluar_bloque_vida(
                img_barra, int(BLOQUE_OBJETIVO * PIXEL_BLOCKS)
            )

            if inicio_barra_valida and not vida_por_debajo_objetivo:
                print(f"Vida por debajo de {BLOQUE_OBJETIVO*100:.0f}% - activando curación")

                keyboard.press_and_release(KEY_TO_PRESS)
                time.sleep(0.05)
        except Exception as e:
            print("[ERROR]", e)

        time.sleep(CHECK_INTERVAL)

def main():
    hwnd = obtener_hwnd_rust()
    if not hwnd:
        print("❌ No se encontró una ventana exactamente llamada 'Rust'.")
        return

    print("✅ Iniciando monitoreo de salud...")

    global intervalo
    global clicks_realizados
    global bloque_critico
    global bloque_objetivo
    global estado_actual
    global cantidad_sin_barra

    while True:
        if not rust_tiene_focus():
            time.sleep(0.2)
            continue

        try:
            img_barra = capturar_region(hwnd, *PUNTO_INICIO, *PUNTO_FIN)
            bloque_0, _ = evaluar_bloque_vida(img_barra, 0)
            bajo_critico, _ = evaluar_bloque_vida(img_barra, bloque_critico)
            bajo_objetivo, _ = evaluar_bloque_vida(img_barra, bloque_objetivo)
            
            if not bloque_0:
                #HACER UNA VALIDACION DEL BLOQUE
                estado_actual = "sin barra"
                cantidad_sin_barra += 1     

            elif not bajo_critico:
                #CAMBIAR A ALGO DINAMICO CONSIDERANDO QUE SOLO LAS MANZANAS GENERAR ALGUN CAMBIO ACA
                for _ in range(4):
                    keyboard.press_and_release(KEY_TO_PRESS)

                estado_actual = "critico"             
                clicks_realizados += 4
                intervalo = CHECK_INTERVAL_MIN  # máxima urgencia

            elif not bajo_objetivo:
                keyboard.press_and_release(KEY_TO_PRESS)
                clicks_realizados += 1
                intervalo = max(CHECK_INTERVAL_MIN, intervalo - ACELERA_INTERVALO)
                estado_actual = "curando"   

            else:
                intervalo = min(CHECK_INTERVAL_MAX, intervalo + REDUCE_INTERVALO)
                estado_actual = "Sin curar"   


        except Exception as e:
            print("[ERROR]", e)

        time.sleep(intervalo)




hilo_monitor = threading.Thread(target=main, daemon=True)
hilo_monitor.start()
iniciar_overlay()
