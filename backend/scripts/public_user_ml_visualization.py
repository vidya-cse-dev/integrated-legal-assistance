import html
from pathlib import Path


def write_confusion_matrix_svg(
    output_path: Path,
    labels: list[str],
    values: list[list[int]],
) -> Path:
    if not labels or len(values) != len(labels):
        raise ValueError("Confusion matrix dimensions do not match its labels.")
    if any(len(row) != len(labels) for row in values):
        raise ValueError("Confusion matrix must be square.")

    cell_size = 56
    label_width = max(170, max(len(label) for label in labels) * 8 + 24)
    top = 170
    right = 28
    bottom = 28
    width = label_width + len(labels) * cell_size + right
    height = top + len(labels) * cell_size + bottom
    maximum = max((value for row in values for value in row), default=0) or 1
    elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}" role="img" '
        'aria-labelledby="title description">',
        '<title id="title">Confusion matrix</title>',
        '<desc id="description">Rows are actual classes and columns are predicted classes.</desc>',
        '<style>text{font-family:Arial,sans-serif;fill:#172c4c}.axis{font-size:13px;font-weight:700}.label{font-size:12px}.value{font-size:14px;font-weight:700}</style>',
        '<text class="axis" x="12" y="24">Actual class</text>',
        (
            f'<text class="axis" x="{label_width + len(labels) * cell_size / 2}" '
            'y="45" text-anchor="middle">Predicted class</text>'
        ),
    ]

    for column, label in enumerate(labels):
        x = label_width + column * cell_size + cell_size / 2
        escaped = html.escape(label)
        elements.append(
            f'<text class="label" transform="translate({x},{top - 14}) '
            f'rotate(-42)" text-anchor="start">{escaped}</text>'
        )

    for row_index, (label, row_values) in enumerate(zip(labels, values)):
        y = top + row_index * cell_size
        elements.append(
            f'<text class="label" x="{label_width - 12}" y="{y + 33}" '
            f'text-anchor="end">{html.escape(label)}</text>'
        )
        for column_index, value in enumerate(row_values):
            x = label_width + column_index * cell_size
            intensity = value / maximum
            shade = round(245 - intensity * 194)
            fill = f"rgb({shade},{shade},{shade + min(10, 255 - shade)})"
            text_color = "#ffffff" if intensity >= 0.55 else "#172c4c"
            elements.extend(
                [
                    f'<rect x="{x}" y="{y}" width="{cell_size}" '
                    f'height="{cell_size}" fill="{fill}" stroke="#ffffff"/>',
                    (
                        f'<text class="value" x="{x + cell_size / 2}" '
                        f'y="{y + cell_size / 2 + 5}" text-anchor="middle" '
                        f'style="fill:{text_color}">{value}</text>'
                    ),
                ]
            )

    elements.append("</svg>")
    output_path.write_text("\n".join(elements) + "\n", encoding="utf-8")
    return output_path
