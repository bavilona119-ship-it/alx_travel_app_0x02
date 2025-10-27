import os
import requests
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views import View
from django.utils.decorators import method_decorator
from .models import Payment

CHAPA_SECRET_KEY = os.getenv("CHAPA_SECRET_KEY")
CHAPA_BASE_URL = os.getenv("CHAPA_BASE_URL", "https://api.chapa.co/v1")


@method_decorator(csrf_exempt, name="dispatch")
class InitiatePaymentView(View):
    def post(self, request):
        """
        Initiate a Chapa payment
        """
        try:
            import json
            data = json.loads(request.body)

            booking_reference = data.get("booking_reference")
            amount = data.get("amount")
            email = data.get("email")

            if not all([booking_reference, amount, email]):
                return JsonResponse({"error": "Missing required fields"}, status=400)

            # Prepare payment payload
            payload = {
                "amount": str(amount),
                "currency": "ETB",
                "email": email,
                "tx_ref": booking_reference,
                "callback_url": f"http://localhost:8000/api/payments/verify/{booking_reference}/",
                "return_url": "http://localhost:8000/payment-success/",
                "customization[title]": "Travel Booking Payment",
                "customization[description]": "Payment for your travel booking",
            }

            headers = {
                "Authorization": f"Bearer {CHAPA_SECRET_KEY}",
                "Content-Type": "application/json",
            }

            response = requests.post(
                f"{CHAPA_BASE_URL}/transaction/initialize",
                json=payload,
                headers=headers,
                timeout=30,
            )

            response_data = response.json()

            if response.status_code != 200 or not response_data.get("status"):
                return JsonResponse(
                    {"error": "Failed to initiate payment", "details": response_data},
                    status=400,
                )

            # Store payment record
            Payment.objects.create(
                booking_reference=booking_reference,
                transaction_id=response_data["data"]["tx_ref"],
                amount=amount,
                email=email,
                status="Pending",
            )

            return JsonResponse(
                {
                    "message": "Payment initiated successfully",
                    "checkout_url": response_data["data"]["checkout_url"],
                }
            )

        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)


@method_decorator(csrf_exempt, name="dispatch")
class VerifyPaymentView(View):
    def get(self, request, booking_reference):
        """
        Verify payment status via Chapa API
        """
        try:
            payment = Payment.objects.filter(booking_reference=booking_reference).first()
            if not payment:
                return JsonResponse({"error": "Payment not found"}, status=404)

            headers = {
                "Authorization": f"Bearer {CHAPA_SECRET_KEY}",
                "Content-Type": "application/json",
            }

            response = requests.get(
                f"{CHAPA_BASE_URL}/transaction/verify/{payment.transaction_id}",
                headers=headers,
                timeout=30,
            )

            response_data = response.json()

            if response.status_code == 200 and response_data.get("status") == "success":
                payment.status = "Completed"
                payment.save()
                return JsonResponse({"message": "Payment verified successfully", "status": "Completed"})

            payment.status = "Failed"
            payment.save()
            return JsonResponse({"message": "Payment verification failed", "status": "Failed"})

        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)
