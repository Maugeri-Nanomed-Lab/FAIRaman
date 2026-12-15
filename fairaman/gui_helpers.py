"""
Shared GUI helper functions for FAIRaman.
"""

from pathlib import Path
import tkinter as tk
from tkinter import messagebox

def _show_completion_report(
    progress_var: tk.StringVar,
    success: int,
    total: int,
    failed: list,
    out_dir: Path,
) -> None:
    """Display a modal summary dialog at the end of a batch conversion."""

    progress_var.set("Conversion complete.")

    msg = (
        f"Conversion complete.\n\n"
        f"✅ Files processed: {success}/{total}\n"
    )

    if failed:
        msg += f"\n❌ Files with errors: {len(failed)}\n"
        msg += "\n".join(f"  • {e}" for e in failed[:5])

        if len(failed) > 5:
            msg += f"\n  … and {len(failed) - 5} more"

    msg += f"\n\n📁 Output written to:\n{out_dir}"

    messagebox.showinfo(
        "FAIRaman — Conversion complete",
        msg
    )

def _confirm_match_report(report) -> bool:
        
        if not report.has_issues:
            return True

        msg = (
            report.summary()
            + "\n\nAmbiguous and unmatched files will be SKIPPED "
            "(no sample metadata is assigned to them).\n"
            "Fix the Excel file or the filenames and run again, "
            "or continue with the files that matched.\n\nContinue?"
        )
        return messagebox.askyesno("FAIRaman — Check Excel filename matching", msg)

def _confirm_core_report(report) -> bool:
    """
    Shows the validation-mode report (files with empty core fields) before
    export. Returns True when nothing is missing or the user continues.
    """
    if not report.has_issues:
        return True

    msg = (
        report.summary()
        + "\n\nYou can fill these fields and run again, or continue; "
        "the missing fields will be written as empty.\n\nContinue?"
    )
    return messagebox.askyesno("FAIRaman — Validation mode: missing core fields", msg)