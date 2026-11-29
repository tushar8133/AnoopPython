import socket
import tkinter as tk
import time
from pathlib import Path
from window import call_in_ui_thread, frame_connection
from log import Log

class Connection:
    def __init__(self):

        self.vna = False
        self._receive_buffer = bytearray()

        frame_connection.grid_rowconfigure(0, weight=1)
        frame_connection.grid_columnconfigure(0, weight=1)

        panel = tk.Frame(frame_connection)
        panel.grid(row=0, column=0, sticky="nsew", padx=40, pady=30)
        panel.grid_columnconfigure(0, minsize=120)
        panel.grid_columnconfigure(1, weight=0)

        GLabel_133 = tk.Label(panel, text="IP ADDRESS", anchor="w")
        GLabel_133.grid(row=0, column=0, sticky="w", padx=(0, 12), pady=8)

        GLabel_735 = tk.Label(panel, text="PORT", anchor="w")
        GLabel_735.grid(row=1, column=0, sticky="w", padx=(0, 12), pady=8)

        EntryIP = tk.Entry(panel, justify="left", width=20)
        EntryIP.insert(0, '127.0.0.1')
        EntryIP.grid(row=0, column=1, sticky="w", pady=8)
        self.EntryIP = EntryIP

        EntryPort = tk.Entry(panel, justify="left", width=20)
        EntryPort.insert(0, '5001')
        EntryPort.grid(row=1, column=1, sticky="w", pady=8)
        self.EntryPort = EntryPort

        button_row = tk.Frame(panel)
        button_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 6))
        button_row.grid_columnconfigure(0, weight=1)
        button_row.grid_columnconfigure(1, weight=1)

        GButton_7 = tk.Button(button_row, text="Connect", command=self.connect)
        GButton_7.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        GButton_956 = tk.Button(button_row, text="Test", command=self.test)
        GButton_956.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        demo_box = tk.LabelFrame(panel, text="Demo", borderwidth=1, relief="groove")
        demo_box.grid(row=4, column=0, columnspan=3, sticky="e", pady=(8, 0))

        for column, sample in enumerate(("Teflon", "FR4", "UM")):
            button = tk.Button(
                demo_box,
                text=sample,
                command=lambda name=sample: self.demo_sample(name),
            )
            button.grid(row=0, column=column, padx=4, pady=4)

        sweep_button = tk.Button(demo_box, text="Sweep", command=self.demo_sweep)
        sweep_button.grid(row=0, column=3, padx=4, pady=4)

        panel.grid_columnconfigure(2, weight=1)
        panel.grid_rowconfigure(3, weight=1)

        self.log = Log(panel, mode="grid", row=3, column=0, columnspan=3)

    def test(self):
        self.log.text("Testing *IDN? ...")
        self.send('*IDN?')
        self.receive()

    def demo_sweep(self):
        self.log.text("Setting hold function to continuous sweep.")
        self.send(":SENSe:HOLD:FUNCtion CONT")

    def demo_sample(self, name):
        self.log.text("Setting hold function for " + name + " demo.")
        self.send(":SENSe:HOLD:FUNCtion HOLD")

        sample_files = {
            "Teflon": "Teflonsample.s2p",
            "FR4": "FR4sample.s2p",
            "UM": "UMsample.s2p",
        }
        sample_path = Path(__file__).resolve().with_name(sample_files[name])
        self.log.text("Loading " + name + " demo sample from " + str(sample_path))
        self.send(":MMEM:LOAD '" + str(sample_path) + "'")
        
    def connect(self):
        try:
            self._receive_buffer.clear()
            self.vna = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            ip = self.EntryIP.get()
            port = int(self.EntryPort.get())
            self.vna.connect((ip, port))
            self.log.text("SOCKET CONNECTED AT, " + ip + ", " + str(port))
        except:
            self.log.text("Connection Problem")

    def send(self, raw):
        try:
            cmd = raw.rstrip('\\n\n') + '\n'
            print(">>>>", cmd)
            self.vna.sendall(cmd.encode())
        except:
            call_in_ui_thread(self.log.text, "Data could not be sent!")

    def wait_for_operation_complete(self):
        while True:
            self.send("*OPC?")
            response = self.receive(False)
            if response is not None and response.strip() == "1":
                return
            time.sleep(0.1)

    def send_when_operation_ready(self, raw):
        self.wait_for_operation_complete()
        self.send(raw)

    def query_when_operation_ready(self, raw):
        self.wait_for_operation_complete()
        self.send(raw)
        return self.receive(False)

    def send_when_operation_complete(self, raw):
        self.wait_for_operation_complete()
        self.send(raw)
        self.wait_for_operation_complete()

    def query_when_operation_complete(self, raw):
        self.wait_for_operation_complete()
        self.send(raw)
        response = self.receive(False)
        self.wait_for_operation_complete()
        return response

    def receive(self, x = True):
        try:
            self.vna.settimeout(2)
            while b"\n" not in self._receive_buffer:
                data = self.vna.recv(2056)
                if not data:
                    raise ConnectionError("VNA connection closed before a response was received")
                self._receive_buffer.extend(data)

            response, _, remaining = self._receive_buffer.partition(b"\n")
            self._receive_buffer = bytearray(remaining)
            output = response.decode().rstrip('\r')
            print("<<<<", output)
            if x == True:
                self.log.text(output)
            return output
        except (AttributeError, OSError, UnicodeDecodeError) as error:
            print("Nothing received!", error)
            call_in_ui_thread(self.log.text, "Nothing received!")
            return None

connection = Connection()
connection.connect()