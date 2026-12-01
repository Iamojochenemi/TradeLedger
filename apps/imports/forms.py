from django import forms

from apps.accounts.models import TradingAccount
from apps.imports.services.parsing import MAX_ATTEMPT_BYTES


class ImportUploadForm(forms.Form):
    account = forms.ModelChoiceField(
        label="Account",
        queryset=TradingAccount.objects.order_by("name"),
        empty_label="Choose an account",
        help_text="Imported records are kept separate per account.",
    )
    file = forms.FileField(
        label="Import file",
        help_text="CSV or plain-text export from your trading platform.",
    )

    def clean_file(self):
        uploaded = self.cleaned_data.get("file")
        if uploaded is None:
            return uploaded

        name = uploaded.name or ""
        if not name.lower().endswith((".csv", ".txt")):
            raise forms.ValidationError(
                "Only CSV or plain-text files are supported for import."
            )

        if uploaded.size > MAX_ATTEMPT_BYTES:
            limit_mib = MAX_ATTEMPT_BYTES // (1024 * 1024)
            raise forms.ValidationError(
                f"The file is larger than the {limit_mib} MiB import limit."
            )

        return uploaded
