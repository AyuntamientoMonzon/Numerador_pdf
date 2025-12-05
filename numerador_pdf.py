import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from tkinter import filedialog, messagebox
import io
import threading
import queue
import json
from PyPDF2 import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import cm

CONFIG_FILE = "config.json"

class PdfNumberingApp:
    def __init__(self, root: ttk.Window):
        self.root = root
        self.root.title("Numerador de PDFs-Dto Informática Ayuntamiento de Monzón")
        self.root.geometry("500x160")
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        self.file_path = ""
        self.queue = queue.Queue()

        # --- Estilo para el indicador de progreso ---
        style = ttk.Style()
        style.configure("info.TLabel", font=("Helvetica", 16, "bold"))
        
        # --- Contenedor Principal ---
        self.main_frame = ttk.Frame(root, padding=(20, 10))
        self.main_frame.pack(fill=BOTH, expand=True)

        # --- Widgets ---
        # Frame superior para selección
        top_frame = ttk.Frame(self.main_frame)
        top_frame.pack(fill=X, pady=5)
        
        self.select_button = ttk.Button(top_frame, text="Seleccionar Archivo PDF", command=self.select_file, bootstyle="info-outline")
        self.select_button.pack(side=LEFT, padx=(0, 10))

        self.has_cover_var = ttk.BooleanVar(value=self.load_config())
        # Usamos un Switch para un look más moderno
        self.cover_check = ttk.Checkbutton(top_frame, text="Portada (no numerar 1ª pág.)", variable=self.has_cover_var, bootstyle="round-toggle")
        self.cover_check.pack(side=LEFT, pady=4)

        # Label para mostrar el archivo
        self.file_label = ttk.Label(self.main_frame, text="Ningún archivo seleccionado", bootstyle="secondary")
        self.file_label.pack(pady=10, fill=X)

        # Frame para la barra de progreso
        self.progress_frame = ttk.Frame(self.main_frame)
        self.progress_frame.pack(fill=X, pady=5) # Eliminado expand=True
        self.progress_label = ttk.Label(self.progress_frame, text="", bootstyle="info")

        # Frame inferior para botones de acción
        bottom_frame = ttk.Frame(self.main_frame)
        bottom_frame.pack(side=BOTTOM, fill=X, pady=(10, 0), anchor=SE)
        
        self.exit_button = ttk.Button(bottom_frame, text="Salir", command=self.on_closing, bootstyle="secondary")
        self.exit_button.pack(side=RIGHT, padx=5)
        
        self.number_button = ttk.Button(bottom_frame, text="Numerar", command=self.start_numbering_thread, bootstyle="primary")
        self.number_button.pack(side=RIGHT)

    def load_config(self):
        try:
            with open(CONFIG_FILE, 'r') as f:
                config = json.load(f)
                return config.get("has_cover", True)
        except (FileNotFoundError, json.JSONDecodeError):
            return True # Default value

    def save_config(self):
        config = {"has_cover": self.has_cover_var.get()}
        with open(CONFIG_FILE, 'w') as f:
            json.dump(config, f)

    def on_closing(self):
        self.save_config()
        self.root.destroy()

    def select_file(self):
        path = filedialog.askopenfilename(
            title="Selecciona un archivo PDF",
            filetypes=[("Archivos PDF", "*.pdf")]
        )
        if path:
            self.file_path = path
            filename = path.split('/')[-1]
            self.file_label.config(text=f"Archivo: {filename}")
    
    def start_numbering_thread(self):
        if not self.file_path:
            messagebox.showerror("Error", "Por favor, selecciona un archivo PDF primero.")
            return
        output_path = filedialog.asksaveasfilename(title="Guardar PDF numerado como...",defaultextension=".pdf", filetypes=[("Archivos PDF", "*.pdf")])
        if not output_path: return

        self.number_button.config(state=DISABLED)
        self.select_button.config(state=DISABLED)
        self.progress_label.pack(side=LEFT, padx=5)

        self.thread = threading.Thread(target=self.execute_numbering, args=(output_path, self.has_cover_var.get()))
        self.thread.start()
        self.root.after(100, self.check_queue)

    def check_queue(self):
        """
        Comprueba la cola de mensajes del hilo de trabajo y actualiza la UI.
        Este método está diseñado para ser más robusto y evitar condiciones de carrera.
        """
        is_task_finished = False
        try:
            # Drenar la cola de todos los mensajes pendientes.
            while True:
                msg = self.queue.get_nowait()
                if isinstance(msg, float):
                    self.progress_label.config(text=f"{msg:.0f}%")
                elif isinstance(msg, Exception):
                    is_task_finished = True
                    messagebox.showerror("Error", f"Ocurrió un error:\n{msg}")
                elif msg == "DONE":
                    is_task_finished = True
                    self.progress_label.config(text="100%")
                    self.root.update_idletasks()
                    messagebox.showinfo("Éxito", "PDF numerado y guardado correctamente.")

        except queue.Empty:
            # La cola está vacía, lo cual es normal.
            pass
        
        # Si la tarea ha terminado, reiniciamos la UI. Si no, programamos otra comprobación.
        if is_task_finished:
            self.number_button.config(state=NORMAL)
            self.select_button.config(state=NORMAL)
            self.progress_label.config(text="")
            self.progress_label.pack_forget()
        else:
            self.root.after(100, self.check_queue)

    def execute_numbering(self, output_path, has_cover):
        try:
            packet = io.BytesIO()
            can = canvas.Canvas(packet, pagesize=letter)
            input_pdf = PdfReader(self.file_path)
            num_pages = len(input_pdf.pages)
            start_page_index = 1 if has_cover else 0
            
            for i in range(num_pages):
                if i >= start_page_index:
                    page_number_text = str(i) if has_cover else str(i + 1)
                    can.setFont("Helvetica-Bold", 10)
                    can.drawCentredString(10.9 * cm, 1.5 * cm, page_number_text)
                can.showPage()
            
            can.save()
            packet.seek(0)
            watermark_pdf = PdfReader(packet)
            output_pdf = PdfWriter()
            
            for i in range(num_pages):
                page = input_pdf.pages[i]
                if i < len(watermark_pdf.pages):
                    page.merge_page(watermark_pdf.pages[i])
                page.compress_content_streams()
                output_pdf.add_page(page)
                self.queue.put((i + 1) / num_pages * 100)
            
            with open(output_path, "wb") as f:
                output_pdf.write(f)
            self.queue.put("DONE")
        except Exception as e:
            self.queue.put(e)

if __name__ == "__main__":
    # Usamos la ventana de ttkbootstrap con el tema "litera"
    root = ttk.Window(themename="litera")
    app = PdfNumberingApp(root)
    root.mainloop()
