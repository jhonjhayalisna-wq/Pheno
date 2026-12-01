from collections.abc import Sequence

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtCharts import (
    QCategoryAxis,
    QChart,
    QChartView,
    QLineSeries,
    QValueAxis,
)
from PySide6.QtWidgets import QGraphicsLineItem, QWidget

from NIR.as7265x import NIRReading, WAVELENGTHS
from .styles import COCOA_GOLD_COLORS, TYPOGRAPHY_SCALE


# Equal-width slots keep all sensor channels evenly spaced on the plot.
_CHANNEL_POSITIONS = {
    wavelength: index
    for index, wavelength in enumerate(WAVELENGTHS)
}
_AXIS_MIN = 0
_AXIS_MAX = len(WAVELENGTHS) - 1
_HORIZONTAL_GRID_VALUES = tuple(range(50, 251, 50))


class SpectrumResponseChart(QChartView):
    def __init__(self, parent: QWidget | None = None) -> None:
        spectrum_series = QLineSeries()
        spectrum_series.setName("AS7265X response")
        line_pen = QPen(QColor(COCOA_GOLD_COLORS["gold"]))
        line_pen.setWidth(3)
        spectrum_series.setPen(line_pen)
        spectrum_series.setPointsVisible(True)

        spectrum_chart = QChart()
        spectrum_chart.addSeries(spectrum_series)
        spectrum_chart.legend().hide()
        spectrum_chart.setBackgroundBrush(
            QColor(COCOA_GOLD_COLORS["card_solid"])
        )
        spectrum_chart.setPlotAreaBackgroundBrush(QColor("#2b1a10"))
        spectrum_chart.setPlotAreaBackgroundVisible(True)

        wavelength_axis = QCategoryAxis()
        wavelength_axis.setTitleText("Wavelength (nm)")
        wavelength_axis.setLabelsPosition(
            QCategoryAxis.AxisLabelsPosition.AxisLabelsPositionOnValue
        )
        wavelength_axis.setLabelsColor(
            QColor(COCOA_GOLD_COLORS["text"])
        )
        wavelength_axis.setTitleBrush(
            QBrush(QColor(COCOA_GOLD_COLORS["gold_text"]))
        )
        wavelength_axis.setLineVisible(False)
        for index, wavelength in enumerate(WAVELENGTHS):
            wavelength_axis.append(str(wavelength), index)
        wavelength_axis.setRange(_AXIS_MIN, _AXIS_MAX)

        channel_font = QFont()
        channel_font.setPixelSize(round(TYPOGRAPHY_SCALE["body"] * 1.5))
        wavelength_label_font = QFont()
        wavelength_label_font.setPixelSize(20)
        wavelength_axis.setLabelsFont(wavelength_label_font)
        wavelength_axis.setLabelsAngle(-90)
        wavelength_axis.setTitleFont(channel_font)
        spectrum_chart.addAxis(
            wavelength_axis,
            Qt.AlignmentFlag.AlignBottom,
        )
        spectrum_series.attachAxis(wavelength_axis)

        intensity_axis = QValueAxis()
        intensity_axis.setTitleText("Intensity")
        intensity_axis.setLabelsColor(QColor(COCOA_GOLD_COLORS["text"]))
        intensity_axis.setTitleBrush(
            QBrush(QColor(COCOA_GOLD_COLORS["gold_text"]))
        )
        intensity_axis.setRange(0, 250)
        intensity_axis.setTickType(QValueAxis.TickType.TicksDynamic)
        intensity_axis.setTickAnchor(0)
        intensity_axis.setTickInterval(50)
        intensity_axis.setGridLineVisible(False)
        intensity_axis.setLabelFormat("%.0f")
        intensity_axis.setLabelsFont(channel_font)
        intensity_axis.setTitleFont(channel_font)
        spectrum_chart.addAxis(intensity_axis, Qt.AlignmentFlag.AlignLeft)
        spectrum_series.attachAxis(intensity_axis)

        super().__init__(spectrum_chart, parent)
        self.setObjectName("nir_spectrum_chart")
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setMinimumHeight(450)
        self.spectrum_chart = spectrum_chart
        self.spectrum_series = spectrum_series
        self._horizontal_grid_lines: list[QGraphicsLineItem] = []
        for value in _HORIZONTAL_GRID_VALUES:
            grid_line = QGraphicsLineItem(spectrum_chart)
            grid_line.setPen(QPen(QColor(COCOA_GOLD_COLORS["header_border"])))
            grid_line.setZValue(2.5)
            grid_line.setData(0, "spectral_horizontal_grid_line")
            grid_line.setData(1, value)
            self._horizontal_grid_lines.append(grid_line)
        spectrum_chart.plotAreaChanged.connect(
            self._position_horizontal_grid_lines
        )
        self._position_horizontal_grid_lines(spectrum_chart.plotArea())

    def _position_horizontal_grid_lines(self, plot_area: QRectF) -> None:
        for grid_line in self._horizontal_grid_lines:
            value = grid_line.data(1)
            y_position = self.spectrum_chart.mapToPosition(
                QPointF(0, value),
                self.spectrum_series,
            ).y()
            grid_line.setLine(
                plot_area.left(),
                y_position,
                plot_area.right(),
                y_position,
            )

    def set_readings(self, readings: Sequence[NIRReading]) -> None:
        self.spectrum_series.replace(
            [
                QPointF(
                    _CHANNEL_POSITIONS[reading.wavelength_nm],
                    reading.value,
                )
                for reading in readings
                if (
                    reading.value is not None
                    and reading.wavelength_nm in _CHANNEL_POSITIONS
                )
            ]
        )

    def clear(self) -> None:
        self.spectrum_series.clear()
