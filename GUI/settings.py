from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QFrame,
    QVBoxLayout,
    QWidget,
)
from .animated_button import AnimatedButton
from .ai_model import (
    bundled_model_file,
    configured_yolo_model_file,
    save_yolo_model_file,
)

try:
    from serial.tools import list_ports
except ImportError:
    list_ports = None


ARDUINO_PORT_SETTINGS_KEY = "arduino/port"


class SettingsPage(QWidget):
    def __init__(self, camera_controller=None, permission_check=None):
        super().__init__()
        self.setObjectName("settings_page")
        self.camera_controller = camera_controller
        self.permission_check = permission_check
        settings = QSettings("PhenoCoater", "PhenoCoater")
        configured_port = str(
            settings.value(ARDUINO_PORT_SETTINGS_KEY, "") or ""
        ).strip()
        self._saved_arduino_port = (
            getattr(camera_controller, "selected_arduino_port", None)
            or configured_port
            or None
        )
        self.setup_ui()
        self.port_refresh_timer = QTimer(self)
        self.port_refresh_timer.timeout.connect(self.refresh_live_settings)
        self.refresh_live_settings()
        self._saved_arduino_port = self.arduino_port_input.currentData()
        self._saved_model_path = self.ai_model_path_input.text()
        self.port_refresh_timer.start(1000)
        if camera_controller is not None:
            camera_controller.set_camera_usage_button(
                self.camera_usage_button
            )
            self.camera_usage_button.toggled.connect(
                camera_controller.set_camera_usage_enabled
            )

    def refresh_serial_ports(self):
        ports = list(list_ports.comports()) if list_ports is not None else []
        port_names = [port.device for port in ports]
        current_port = self.arduino_port_input.currentData()

        arduino_port = next(
            (
                port.device
                for port in ports
                if self.camera_controller is not None
                and self.camera_controller.is_arduino_port(port)
            ),
            None,
        )
        preferred_port = current_port or self._saved_arduino_port
        selected_port = preferred_port
        if selected_port not in port_names and selected_port is None:
            selected_port = arduino_port
        if selected_port is None and port_names:
            selected_port = port_names[0]
        missing_port = (
            selected_port
            if selected_port is not None and selected_port not in port_names
            else None
        )
        expected_ports = port_names + (
            [missing_port] if missing_port is not None else []
        )

        existing_ports = [
            self.arduino_port_input.itemData(index)
            for index in range(1, self.arduino_port_input.count())
        ]
        if (
            self.arduino_port_input.count() == len(expected_ports) + 1
            and existing_ports == expected_ports
            and current_port == selected_port
        ):
            return

        signals_were_blocked = self.arduino_port_input.blockSignals(True)
        self.arduino_port_input.clear()
        self.arduino_port_input.addItem("No serial ports detected", None)
        for port_name in port_names:
            self.arduino_port_input.addItem(port_name, port_name)
        if missing_port is not None:
            self.arduino_port_input.addItem(
                f"{missing_port} (not detected)",
                missing_port,
            )
        self.arduino_port_input.setCurrentIndex(
            self.arduino_port_input.findData(selected_port)
            if selected_port is not None
            else 0
        )
        self.arduino_port_input.setEnabled(bool(port_names))
        self.arduino_port_input.blockSignals(signals_were_blocked)

    def refresh_live_settings(self):
        self.refresh_serial_ports()

        baud_rate = getattr(self.camera_controller, "arduino_baud_rate", 115200)
        arduino_serial = getattr(self.camera_controller, "arduino_serial", None)
        if arduino_serial is not None:
            baud_rate = arduino_serial.baudrate
        self.baud_rate_input.setText(str(baud_rate))

        camera_source = getattr(self.camera_controller, "camera_source", 0)
        cameras = QMediaDevices.videoInputs()
        if isinstance(camera_source, int) and 0 <= camera_source < len(cameras):
            camera_name = cameras[camera_source].description()
        else:
            camera_name = "No camera detected"
        self.camera_source_input.setText(camera_name)

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(8)

        def add_centered_form_row(form, text, field):
            label = QLabel(text)
            label.setAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            form.addRow(label, field)

        header = QHBoxLayout()
        title_column = QVBoxLayout()
        title_label = QLabel("SYSTEM SETTINGS")
        title_label.setObjectName("page_title")
        title_label.setStyleSheet("font-size: 35px; font-weight: bold;")
        title_column.addWidget(title_label)
        header.addLayout(title_column)
        header.addStretch()
        camera_usage_button = AnimatedButton("CAMERA USAGE: ENABLED")
        camera_usage_button.setObjectName("camera_usage_button")
        camera_usage_button.setCheckable(True)
        camera_usage_button.setChecked(
            getattr(self.camera_controller, "camera_usage_enabled", True)
        )
        self.camera_usage_button = camera_usage_button
        header.addWidget(camera_usage_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        connection_form = QFormLayout()
        connection_form.setLabelAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        connection_form.setHorizontalSpacing(10)
        connection_form.setVerticalSpacing(8)
        port_input = QComboBox()
        port_input.setObjectName("arduino_port_input")
        self.arduino_port_input = port_input
        add_centered_form_row(connection_form, "ARDUINO", port_input)
        baud_input = QLineEdit()
        baud_input.setReadOnly(True)
        self.baud_rate_input = baud_input
        add_centered_form_row(connection_form, "BAUD RATE", baud_input)
        camera_input = QLineEdit()
        camera_input.setReadOnly(True)
        self.camera_source_input = camera_input
        add_centered_form_row(connection_form, "CAMERA SOURCE", camera_input)
        model_path_input = QLineEdit(str(configured_yolo_model_file()))
        model_path_input.setReadOnly(True)
        self.ai_model_path_input = model_path_input
        model_path_row = QHBoxLayout()
        model_path_row.addWidget(model_path_input)
        browse_model_button = AnimatedButton("BROWSE")
        browse_model_button.setObjectName("ai_model_browse_button")
        browse_model_button.clicked.connect(self._browse_ai_model_file)
        model_path_row.addWidget(browse_model_button)
        add_centered_form_row(connection_form, "YOLO MODEL WEIGHTS", model_path_row)
        connection_panel = QFrame()
        connection_panel.setObjectName("settings_panel")
        connection_panel.setLayout(connection_form)
        layout.addWidget(connection_panel)

        actions = QHBoxLayout()
        actions.addStretch()
        reset_button = AnimatedButton("RESET")
        reset_button.setObjectName("settings_reset_button")
        save_button = AnimatedButton("SAVE SETTINGS")
        save_button.setObjectName("settings_save_button")
        save_state = QLabel()
        save_state.setObjectName("settings_save_state")
        if getattr(self.camera_controller, "ai_model_error", ""):
            save_state.setText(
                f"AI MODEL NOT READY: "
                f"{self.camera_controller.ai_model_error}"
            )
        elif getattr(self.camera_controller, "ai_model_warning", ""):
            save_state.setText(
                f"AI MODEL COVERAGE WARNING: "
                f"{self.camera_controller.ai_model_warning}"
            )

        def reset_settings():
            if self.permission_check is not None and not self.permission_check():
                save_state.setText("ADMINISTRATOR ACCESS REQUIRED")
                return
            arduino_index = self.arduino_port_input.findData(
                self._saved_arduino_port
            )
            if arduino_index >= 0:
                self.arduino_port_input.setCurrentIndex(arduino_index)
            self.ai_model_path_input.setText(self._saved_model_path)
            save_state.setText("SETTINGS RESET")

        def save_settings():
            if self.permission_check is not None and not self.permission_check():
                save_state.setText("ADMINISTRATOR ACCESS REQUIRED")
                return
            model_path = self.ai_model_path_input.text().strip()
            if self.camera_controller is not None:
                set_model_file = getattr(
                    self.camera_controller,
                    "set_ai_model_file",
                    None,
                )
                if set_model_file is not None:
                    if not set_model_file(model_path):
                        save_state.setText(
                            "AI MODEL NOT LOADED: "
                            f"{self.camera_controller.ai_model_error}"
                        )
                        return
                else:
                    save_state.setText(
                        "AI MODEL SELECTION IS UNAVAILABLE."
                    )
                    return
            else:
                selected_model = (
                    Path(model_path).expanduser()
                    if model_path
                    else bundled_model_file()
                )
                if not selected_model.is_file():
                    save_state.setText(
                        f"AI MODEL FILE NOT FOUND: {selected_model}"
                    )
                    return
                save_yolo_model_file(
                    None
                    if selected_model.resolve()
                    == bundled_model_file().resolve()
                    else selected_model
                )
            selected_port = self.arduino_port_input.currentData()
            set_arduino_port = getattr(
                self.camera_controller,
                "set_arduino_port",
                None,
            )
            if set_arduino_port is not None:
                set_arduino_port(selected_port)
            settings = QSettings("PhenoCoater", "PhenoCoater")
            if selected_port:
                settings.setValue(ARDUINO_PORT_SETTINGS_KEY, selected_port)
            else:
                settings.remove(ARDUINO_PORT_SETTINGS_KEY)
            self._saved_arduino_port = selected_port
            self._saved_model_path = self.ai_model_path_input.text()
            save_state.setText("SETTINGS SAVED")
            model_warning = getattr(
                self.camera_controller,
                "ai_model_warning",
                "",
            )
            if model_warning:
                save_state.setText(
                    f"SETTINGS SAVED. AI MODEL COVERAGE WARNING: "
                    f"{model_warning}"
                )

        reset_button.clicked.connect(reset_settings)
        save_button.clicked.connect(save_settings)
        actions.addWidget(save_state)
        actions.addWidget(reset_button)
        actions.addWidget(save_button)
        layout.addLayout(actions)
        layout.addStretch()

    def _browse_ai_model_file(self) -> None:
        current_path = self.ai_model_path_input.text().strip()
        start_path = current_path or str(bundled_model_file())
        model_file, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "Select YOLO model weights",
            start_path,
            "YOLO weights (*.pt);;All files (*)",
        )
        if model_file:
            self.ai_model_path_input.setText(model_file)
