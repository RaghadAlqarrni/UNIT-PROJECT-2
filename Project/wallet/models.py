from django.contrib.auth.models import User
from django.db import models


class Payment(models.Model):
    """A wallet top-up.

    Card details are never stored. Only the last four digits are kept so the
    user can recognise the card in their history. In this demo build the
    payment is simulated; a real deployment would hand the card form to a
    payment gateway (for example Moyasar) and store only its reference id.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    card_last4 = models.CharField(max_length=4, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_date = models.DateTimeField(auto_now_add=True)
    is_successful = models.BooleanField(default=False)

    class Meta:
        ordering = ["-payment_date"]

    def __str__(self):
        return f"Payment #{self.id} by {self.user.username}"
