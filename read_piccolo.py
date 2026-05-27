import asyncio
import serial
import time

import flet as ft

SERIAL_PORT = "/dev/ttyUSB0"
BAUD_RATE = 9600
REPORT_TIMEOUT_SECONDS = 10

piccolo_exp = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)


def raw_read():
    lines = []
    deadline = None
    timed_out = False
    report_started = False

    while True:
        if deadline is not None and time.monotonic() >= deadline:
            timed_out = True
            break

        line = piccolo_exp.readline().decode("utf-8", errors="replace").rstrip("\r\n")

        if not line.strip():
            continue

        if not report_started:
            if not line.strip().lower().startswith("piccolo xpress"):
                continue

            report_started = True
            deadline = time.monotonic() + REPORT_TIMEOUT_SECONDS
            lines.append(line)
            continue

        if line.startswith("HEM"):
            break

        lines.append(line)

    report = "\n".join(lines)
    print(report)
    return report, timed_out


def parse_results(raw_str: str):
    lines = raw_str.splitlines()
    results = {}
    in_results = False

    for line in lines:
        stripped = line.strip()

        if not in_results:
            if stripped and set(stripped) == {"."}:
                in_results = True
            continue

        if stripped.startswith("QC"):
            break

        parts = line.split()
        if len(parts) < 2:
            continue

        test_name = parts[0]
        test_result = parts[1]
        results[test_name] = test_result
    
    # Reorder according to preferred layout
    preferred_order = [
        "ALB", "ALP", "ALT", "AMY", "AST", "BUN", "CA", 
        "CRE", "GGT", "GLU", "TBIL", "TP", "UA"
    ]
    
    ordered_results = {}
    # Extract keys in the preferred order
    for preferred_key in preferred_order:
        # Accommodate potential case differences (like Ca vs CA)
        for actual_key in list(results.keys()):
            if actual_key.upper() == preferred_key:
                ordered_results[actual_key] = results[actual_key]
                break

    # Add any remaining keys not in the preferred list at the end
    for actual_key in results.keys():
        if actual_key not in ordered_results:
            ordered_results[actual_key] = results[actual_key]

    print(ordered_results)

    return ordered_results


def results_to_tsv(results):
    if not results:
        return ""

    keys = list(results.keys())
    value_row = "\n".join(results[key] for key in keys)
    return f"{value_row}"


def results_to_rows(results):
    return [
        ft.DataRow(
            cells=[
                ft.DataCell(ft.Text(name)),
                ft.DataCell(ft.Text(value)),
            ]
        )
        for name, value in results.items()
    ]


async def main(page: ft.Page):
    page.title = "Piccolo Xpress Results Reader"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.window.width = 900
    page.window.height = 720
    page.scroll = ft.ScrollMode.AUTO

    current_results = {}

    status_text = ft.Text("Ready to read a sample.", size=14, weight=ft.FontWeight.W_500)
    tsv_preview = ft.TextField(
        label="Spreadsheet paste preview",
        value="",
        multiline=True,
        read_only=True,
        min_lines=3,
        max_lines=5,
    )
    results_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("Chemistry")),
            ft.DataColumn(ft.Text("Value")),
        ],
        rows=[],
        column_spacing=32,
        data_row_min_height=44,
    )

    copy_button = ft.Button(content="Copy values to clipboard", disabled=True)

    def refresh_results_view(results):
        nonlocal current_results

        current_results = dict(results)
        results_table.rows = results_to_rows(current_results)
        tsv_preview.value = results_to_tsv(current_results)
        copy_button.disabled = not bool(current_results)

    async def read_loop():
        print("read_loop started")
        while True:
            print("Loop iteration started")
            status_text.value = "Waiting for sample data..."
            # Keep copy button enabled if there are previous results
            copy_button.disabled = not bool(current_results)
            page.update()

            print("Calling raw_read")
            report, timed_out = await asyncio.to_thread(raw_read)
            print(f"raw_read finished, timed_out={timed_out}, report len={len(report)}")
            results = parse_results(report)
            refresh_results_view(results)

            if timed_out:
                status_text.value = "Read stopped after timeout."
            elif results:
                status_text.value = f"Read {len(results)} results."
            else:
                status_text.value = "No results found in the report."

            page.update()
            await asyncio.sleep(2)

    async def handle_copy(_event):
        if not current_results:
            return

        clipboard_text = results_to_tsv(current_results)
        await page.clipboard.set(clipboard_text)
        page.snack_bar = ft.SnackBar(ft.Text("Results copied to clipboard."))
        page.snack_bar.open = True
        page.update()

    copy_button.on_click = handle_copy

    page.add(
        ft.Container(
            padding=20,
            content=ft.Column(
                expand=True,
                spacing=16,
                controls=[
                    ft.Text("Piccolo Xpress Results Reader", size=24, weight=ft.FontWeight.BOLD),
                    ft.Row([copy_button], spacing=12),
                    status_text,
                    ft.Container(
                        padding=16,
                        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                        border_radius=12,
                        content=ft.Column(
                            spacing=12,
                            controls=[
                                ft.Text("Parsed results", size=16, weight=ft.FontWeight.W_600),
                                results_table,
                            ],
                        ),
                    ),
                    tsv_preview,
                ],
            ),
        )
    )

    page.run_task(read_loop)

ft.run(main)

    