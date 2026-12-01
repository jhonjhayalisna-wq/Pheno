import math

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import (
    QColor,
    QDoubleValidator,
    QPalette,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class ResultsPage(QWidget):
    STEP_LABELS = ("START", "TARE", "WEIGHT", "FINISH")
    WEIGHT_ERROR = "Enter the weight in grams (more than 0)."

    def __init__(self, dashboard):
        super().__init__()
        self.setObjectName("results_page")
        self.dashboard = dashboard
        self.arduino_connected = bool(
            getattr(dashboard, "arduino_connected", False)
        )
        self.calibration_step = 1
        self.calibration_running = False
        self.waiting_for_arduino = False
        self.needs_firmware_restart = False
        self.status_message = ""
        self.status_is_error = False
        self.setup_ui()

        message_signal = getattr(dashboard, "nir_message_received", None)
        if message_signal is not None:
            message_signal.connect(self.append_load_cell_response)
        connection_signal = getattr(
            dashboard,
            "arduino_connection_changed",
            None,
        )
        if connection_signal is not None:
            connection_signal.connect(self.set_arduino_connected)

        self._refresh_wizard()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(8)

        title_label = QLabel("WEIGHT SETTINGS")
        title_label.setObjectName("page_title")
        title_label.setStyleSheet("font-size: 42px; font-weight: bold;")
        layout.addWidget(title_label)

        monitor_panel = QFrame()
        monitor_panel.setObjectName("settings_panel")
        monitor_layout = QVBoxLayout(monitor_panel)
        monitor_layout.setContentsMargins(16, 16, 16, 16)
        monitor_layout.setSpacing(16)

        self._create_calibration_wizard(monitor_layout)

        response_header = QHBoxLayout()
        response_header.setContentsMargins(0, 0, 0, 0)
        response_label = QLabel("ARDUINO SERIAL MONITOR")
        response_label.setObjectName("weight_response_label")
        response_header.addWidget(response_label)
        response_header.addStretch()
        self.clear_monitor_button = QPushButton("CLEAR")
        self.clear_monitor_button.setObjectName("weight_clear_monitor")
        response_header.addWidget(self.clear_monitor_button)
        monitor_layout.addLayout(response_header)

        self.load_cell_response = QPlainTextEdit()
        self.load_cell_response.setObjectName("weight_load_cell_response")
        self.load_cell_response.setReadOnly(True)
        self.load_cell_response.setMinimumHeight(220)
        self.load_cell_response.setMaximumBlockCount(1000)
        self.load_cell_response.setPlaceholderText(
            "ARDUINO RESPONSES AND LOAD-CELL READINGS WILL APPEAR HERE."
        )
        log_palette = self.load_cell_response.palette()
        log_palette.setColor(
            QPalette.ColorRole.PlaceholderText,
            QColor("#9a8068"),
        )
        self.load_cell_response.setPalette(log_palette)
        self.clear_monitor_button.clicked.connect(
            self.load_cell_response.clear
        )
        monitor_layout.addWidget(self.load_cell_response)

        layout.addWidget(monitor_panel)
        layout.addStretch()

        monitor_panel.setStyleSheet(
            """
            QFrame#settings_panel {
                background-color: #3f241a;
                border: 1px solid #8a5a1c;
                border-radius: 14px;
            }
            QFrame#weight_calibration_instruction {
                background-color: #2a1508;
                border: 1px solid rgba(224, 165, 38, 0.35);
                border-radius: 12px;
            }
            QLabel#weight_response_label {
                color: #fdf3e0;
                font-size: 24px;
                font-weight: 700;
            }
            QLabel#weight_load_cell_badge {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #e0a526, stop:1 #f7c948);
                border-radius: 8px;
                color: #2a1508;
                font-size: 21px;
                font-weight: 700;
                padding: 12px 18px;
            }
            QLabel#weight_calibration_step_title {
                color: #fdf3e0;
                font-size: 27px;
                font-weight: 700;
            }
            QLabel#weight_calibration_step_description,
            QLabel#weight_calibration_step_name,
            QLabel#weight_calibration_unit {
                color: #ecc98a;
                font-size: 21px;
            }
            QLabel#weight_calibration_step_circle {
                background-color: transparent;
                border: 1px solid rgba(224, 165, 38, 0.35);
                border-radius: 24px;
                color: #9a8068;
                font-size: 21px;
                font-weight: 700;
            }
            QFrame#weight_calibration_step_line {
                background-color: rgba(224, 165, 38, 0.35);
                border: none;
                max-height: 3px;
            }
            QLineEdit#weight_calibration_mass {
                background-color: #1d110a;
                border: 1px solid rgba(224, 165, 38, 0.6);
                border-radius: 8px;
                color: #fdf3e0;
                font-size: 24px;
                min-height: 57px;
                padding: 6px 15px;
            }
            QLineEdit#weight_calibration_mass:focus {
                border-color: #f7c948;
            }
            QPushButton#weight_calibration_primary {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #e0a526, stop:1 #f7c948);
                border: 1px solid #e0a526;
                border-radius: 8px;
                color: #2a1508;
                font-size: 21px;
                font-weight: 700;
                min-height: 60px;
                padding: 12px 21px;
            }
            QPushButton#weight_calibration_primary:hover {
                background-color: #f7c948;
            }
            QPushButton#weight_calibration_secondary,
            QPushButton#weight_clear_monitor {
                background-color: rgba(255, 235, 200, 0.09);
                border: 1px solid rgba(224, 165, 38, 0.5);
                border-radius: 8px;
                color: #fdf3e0;
                font-size: 20px;
                font-weight: 700;
                min-height: 60px;
                padding: 12px 21px;
            }
            QPushButton#weight_calibration_secondary:hover,
            QPushButton#weight_clear_monitor:hover {
                background-color: rgba(224, 165, 38, 0.18);
            }
            QPushButton#weight_calibration_primary:disabled,
            QPushButton#weight_calibration_secondary:disabled {
                background-color: rgba(255, 235, 200, 0.05);
                border-color: rgba(224, 165, 38, 0.2);
                color: #9a8068;
            }
            QLabel#weight_calibration_status {
                color: #ecc98a;
                font-size: 20px;
            }
            QPlainTextEdit#weight_load_cell_response {
                background-color: #1d110a;
                border: 1px solid rgba(224, 165, 38, 0.35);
                border-radius: 8px;
                color: #fdf3e0;
                font-size: 21px;
                min-height: 220px;
                padding: 10px;
            }
            """
        )

    def _create_calibration_wizard(self, parent_layout) -> None:
        wizard_layout = QVBoxLayout()
        wizard_layout.setContentsMargins(0, 0, 0, 0)
        wizard_layout.setSpacing(16)

        wizard_header = QHBoxLayout()
        wizard_header.setContentsMargins(0, 0, 0, 0)
        self.load_cell_badge = QLabel("LOAD CELL 1")
        self.load_cell_badge.setObjectName("weight_load_cell_badge")
        wizard_header.addWidget(self.load_cell_badge)
        wizard_header.addStretch()
        self.wizard_status_label = QLabel()
        self.wizard_status_label.setObjectName("weight_calibration_status")
        self.wizard_status_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        wizard_header.addWidget(self.wizard_status_label)
        wizard_layout.addLayout(wizard_header)

        self.step_tracker = QWidget()
        self.step_tracker.setObjectName("weight_calibration_step_tracker")
        tracker_grid = QGridLayout(self.step_tracker)
        tracker_grid.setContentsMargins(0, 4, 0, 4)
        tracker_grid.setHorizontalSpacing(0)
        tracker_grid.setVerticalSpacing(6)
        self.step_circles: list[QLabel] = []
        self.step_names: list[QLabel] = []
        self.step_lines: list[QFrame] = []
        for index, name in enumerate(self.STEP_LABELS):
            column = index * 2
            circle = QLabel(str(index + 1))
            circle.setObjectName("weight_calibration_step_circle")
            circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
            circle.setFixedSize(48, 48)
            tracker_grid.addWidget(
                circle,
                0,
                column,
                Qt.AlignmentFlag.AlignCenter,
            )
            step_name = QLabel(name)
            step_name.setObjectName("weight_calibration_step_name")
            step_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tracker_grid.addWidget(step_name, 1, column)
            tracker_grid.setColumnMinimumWidth(column, 60)
            self.step_circles.append(circle)
            self.step_names.append(step_name)
            if index < len(self.STEP_LABELS) - 1:
                line = QFrame()
                line.setObjectName("weight_calibration_step_line")
                line.setFixedHeight(3)
                tracker_grid.addWidget(
                    line,
                    0,
                    column + 1,
                    Qt.AlignmentFlag.AlignVCenter,
                )
                tracker_grid.setColumnStretch(column + 1, 1)
                self.step_lines.append(line)
        wizard_layout.addWidget(self.step_tracker)

        instruction_card = QFrame()
        instruction_card.setObjectName("weight_calibration_instruction")
        instruction_layout = QVBoxLayout(instruction_card)
        instruction_layout.setContentsMargins(20, 18, 20, 18)
        instruction_layout.setSpacing(12)

        self.instruction_title = QLabel()
        self.instruction_title.setObjectName(
            "weight_calibration_step_title"
        )
        instruction_layout.addWidget(self.instruction_title)
        self.instruction_description = QLabel()
        self.instruction_description.setObjectName(
            "weight_calibration_step_description"
        )
        self.instruction_description.setWordWrap(True)
        instruction_layout.addWidget(self.instruction_description)

        self.weight_entry_row = QWidget()
        weight_layout = QHBoxLayout(self.weight_entry_row)
        weight_layout.setContentsMargins(0, 0, 0, 0)
        weight_layout.setSpacing(12)
        self.weight_input = QLineEdit()
        self.weight_input.setObjectName("weight_calibration_mass")
        self.weight_input.setPlaceholderText("Enter known weight")
        self.weight_input.setMaxLength(16)
        validator = QDoubleValidator(0.0, 100000.0, 2, self.weight_input)
        validator.setNotation(QDoubleValidator.Notation.StandardNotation)
        validator.setLocale(QLocale.c())
        self.weight_input.setValidator(validator)
        self.weight_input.textChanged.connect(
            self._clear_weight_validation_error
        )
        weight_layout.addWidget(self.weight_input, 1)
        self.weight_unit_label = QLabel("grams")
        self.weight_unit_label.setObjectName("weight_calibration_unit")
        weight_layout.addWidget(self.weight_unit_label)
        instruction_layout.addWidget(self.weight_entry_row)

        self.primary_button = QPushButton()
        self.primary_button.setObjectName("weight_calibration_primary")
        self.primary_button.clicked.connect(self._handle_primary_action)
        self.cancel_button = QPushButton("CANCEL")
        self.cancel_button.setObjectName("weight_calibration_secondary")
        self.cancel_button.clicked.connect(self._cancel_calibration)
        action_layout = QHBoxLayout()
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(12)
        action_layout.addWidget(self.primary_button)
        action_layout.addWidget(self.cancel_button)
        action_layout.addStretch()
        instruction_layout.addLayout(action_layout)
        wizard_layout.addWidget(instruction_card)
        parent_layout.addLayout(wizard_layout)
        self._refresh_wizard()

    def set_arduino_connected(self, connected: bool) -> None:
        self.arduino_connected = bool(connected)
        self._refresh_wizard()

    def _refresh_wizard(self) -> None:
        titles = {
            1: (
                "EMPTY THE LOAD CELL",
                "Empty the platform, then start calibration.",
                "START CALIBRATION",
            ),
            2: (
                "TARE (SET TO ZERO)",
                "Keep the platform empty while the Arduino tares it.",
                "TARE",
            ),
            3: (
                "PLACE A KNOWN WEIGHT",
                "Place a known weight on the platform and enter its mass in grams.",
                "CONFIRM WEIGHT",
            ),
            4: (
                "REMOVE THE WEIGHT",
                "Remove the known weight before finishing calibration.",
                "FINISH",
            ),
            5: (
                "CALIBRATION COMPLETE",
                "Load Cell 1 is calibrated and ready to use.",
                "CALIBRATE ANOTHER",
            ),
        }
        title, description, button_text = titles[self.calibration_step]
        self.instruction_title.setText(title)
        self.instruction_description.setText(description)
        self.primary_button.setText(button_text)
        self.weight_entry_row.setVisible(self.calibration_step == 3)
        self.cancel_button.setVisible(self.calibration_step in (2, 3, 4))

        self._refresh_step_tracker()

        if not self.arduino_connected:
            self.wizard_status_label.setText("SYSTEM NOT CONNECTED")
            self.wizard_status_label.setStyleSheet(
                "color: #ff8a6b; font-size: 20px;"
            )
        elif self.needs_firmware_restart:
            self.wizard_status_label.setText(
                "Cancelled in the UI only. Restart the Arduino before starting again."
            )
            self.wizard_status_label.setStyleSheet(
                "color: #ff8a6b; font-size: 20px;"
            )
        elif self.status_message:
            self.wizard_status_label.setText(self.status_message)
            status_color = (
                "#ff8a6b" if self.status_is_error else "#ecc98a"
            )
            self.wizard_status_label.setStyleSheet(
                f"color: {status_color}; font-size: 20px;"
            )
        elif self.waiting_for_arduino:
            self.wizard_status_label.setText(
                "WAITING FOR ARDUINO RESPONSE..."
            )
            self.wizard_status_label.setStyleSheet(
                "color: #ecc98a; font-size: 20px;"
            )
        else:
            self.wizard_status_label.clear()

        can_interact = (
            self.arduino_connected
            and not self.waiting_for_arduino
            and not self.needs_firmware_restart
        )
        self.primary_button.setEnabled(can_interact)
        self.cancel_button.setEnabled(
            self.arduino_connected and not self.waiting_for_arduino
        )
        self.weight_input.setEnabled(
            can_interact and self.calibration_step == 3
        )

    def _refresh_step_tracker(self) -> None:
        for index, (circle, step_name) in enumerate(
            zip(self.step_circles, self.step_names)
        ):
            step_number = index + 1
            if self.calibration_step == 5 or step_number < self.calibration_step:
                state = "done"
                circle.setText("✓")
                circle.setStyleSheet(
                    "background-color: #e0a526; border: 1px solid #e0a526;"
                    "border-radius: 24px; color: #2a1508;"
                    "font-size: 24px; font-weight: 700;"
                )
                step_name.setStyleSheet("color: #ecc98a; font-size: 20px;")
            elif step_number == self.calibration_step:
                state = "current"
                circle.setText(str(step_number))
                circle.setStyleSheet(
                    "background-color: #1d110a; border: 2px solid #f7c948;"
                    "border-radius: 24px; color: #fdf3e0;"
                    "font-size: 21px; font-weight: 700;"
                )
                step_name.setStyleSheet(
                    "color: #fdf3e0; font-size: 20px; font-weight: 700;"
                )
            else:
                state = "upcoming"
                circle.setText(str(step_number))
                circle.setStyleSheet(
                    "background-color: transparent;"
                    "border: 1px solid rgba(224, 165, 38, 0.35);"
                    "border-radius: 24px; color: #9a8068;"
                    "font-size: 21px;"
                )
                step_name.setStyleSheet("color: #9a8068; font-size: 20px;")
            circle.setProperty("step_state", state)
        for index, line in enumerate(self.step_lines):
            line.setStyleSheet(
                "background-color: #e0a526;"
                if self.calibration_step == 5
                or index + 1 < self.calibration_step
                else "background-color: rgba(224, 165, 38, 0.35);"
            )

    def _handle_primary_action(self) -> None:
        if not self.arduino_connected or self.waiting_for_arduino:
            return
        if self.needs_firmware_restart:
            return
        if self.calibration_step == 5:
            self.calibration_step = 1
            self.calibration_running = False
            self.status_message = ""
            self.status_is_error = False
            self._refresh_wizard()
            return

        if self.calibration_step == 3:
            try:
                weight_grams = float(self.weight_input.text().strip())
            except ValueError:
                weight_grams = math.nan
            if not math.isfinite(weight_grams) or weight_grams <= 0:
                self.status_message = self.WEIGHT_ERROR
                self.status_is_error = True
                self._refresh_wizard()
                return
            command = f"K1,{weight_grams:.2f}"
        else:
            command = "C"

        if self._send_calibration_command(command):
            self.status_message = ""
            self.status_is_error = False
            self.waiting_for_arduino = True
            self.calibration_running = True
            self._refresh_wizard()

    def _send_calibration_command(self, command: str) -> bool:
        send_command = getattr(self.dashboard, "send_serial_command", None)
        if not callable(send_command) or not send_command(command):
            self.status_message = "Could not send command. Check the Arduino connection."
            self.status_is_error = True
            self._append_monitor_line(
                "Send failed: Arduino is not connected."
            )
            self._refresh_wizard()
            return False
        self._append_monitor_line(f"> {command}", sent=True)
        return True

    def _cancel_calibration(self) -> None:
        if (
            not self.arduino_connected
            or self.waiting_for_arduino
            or self.calibration_step not in (2, 3, 4)
        ):
            return
        self.calibration_step = 1
        self.calibration_running = False
        self.waiting_for_arduino = False
        self.needs_firmware_restart = True
        self.status_message = ""
        self.status_is_error = False
        self._refresh_wizard()

    def _clear_weight_validation_error(self) -> None:
        if self.status_message == self.WEIGHT_ERROR:
            self.status_message = ""
            self.status_is_error = False
            self._refresh_wizard()

    def _append_monitor_line(self, text: str, sent: bool = False) -> None:
        cursor = self.load_cell_response.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if not self.load_cell_response.document().isEmpty():
            cursor.insertBlock()
        char_format = QTextCharFormat()
        char_format.setForeground(
            QColor("#e0a526" if sent else "#fdf3e0")
        )
        cursor.insertText(text, char_format)
        self.load_cell_response.setTextCursor(cursor)
        self.load_cell_response.ensureCursorVisible()

    def append_load_cell_response(self, message: str) -> None:
        if not isinstance(message, str):
            return
        message = message.strip()
        if not message:
            return
        self._append_monitor_line(message)
        normalized = message.casefold()

        if self.needs_firmware_restart and (
            "empty load cell 1 and send c to start" in normalized
            or "calibration complete: good-bean load cell is ready" in normalized
        ):
            self.needs_firmware_restart = False
            self.status_message = ""
            self.status_is_error = False
            self._refresh_wizard()
            return

        if not self.waiting_for_arduino:
            return
        if normalized.startswith("error:"):
            self.waiting_for_arduino = False
            self.status_message = message
            self.status_is_error = True
            self._refresh_wizard()
            return

        expected_prompts = {
            1: "empty load cell 1 and send c to tare",
            2: "place a known weight on load cell 1 and enter grams",
            3: "remove the weight and send c to finish",
            4: "calibration complete: good-bean load cell is calibrated",
        }
        expected_prompt = expected_prompts.get(self.calibration_step)
        if expected_prompt is None or expected_prompt not in normalized:
            return

        self.waiting_for_arduino = False
        self.status_message = ""
        self.status_is_error = False
        if self.calibration_step == 4:
            self.calibration_step = 5
            self.calibration_running = False
        else:
            self.calibration_step += 1
        self._refresh_wizard()
