"""Stop storing card data.

Keeps only the last four digits of each existing card, then drops the full
card number, CVV, expiry date and cardholder name columns.
"""

from django.db import migrations, models


def keep_last_four(apps, schema_editor):
    Payment = apps.get_model("wallet", "Payment")
    for payment in Payment.objects.all().only("id", "card_number"):
        digits = "".join(ch for ch in (payment.card_number or "") if ch.isdigit())
        Payment.objects.filter(pk=payment.pk).update(card_last4=digits[-4:])


class Migration(migrations.Migration):

    dependencies = [
        ("wallet", "0001_initial"),
    ]

    operations = [
        migrations.AlterModelOptions(name="payment", options={"ordering": ["-payment_date"]}),
        migrations.AddField(
            model_name="payment",
            name="card_last4",
            field=models.CharField(blank=True, max_length=4),
        ),
        migrations.RunPython(keep_last_four, migrations.RunPython.noop),
        migrations.RemoveField(model_name="payment", name="card_number"),
        migrations.RemoveField(model_name="payment", name="cvv"),
        migrations.RemoveField(model_name="payment", name="expiry_date"),
        migrations.RemoveField(model_name="payment", name="card_name"),
        migrations.AlterField(
            model_name="payment",
            name="amount",
            field=models.DecimalField(decimal_places=2, max_digits=12),
        ),
    ]
