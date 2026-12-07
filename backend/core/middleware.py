from django.http import JsonResponse

class ApiEnvelopeMiddleware:
    """Keep middleware/proxy-facing failures JSON and private responses uncacheable."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith('/api/'):
            if response.status_code >= 400 and not response.get('Content-Type', '').startswith('application/json'):
                code = {400: 'BAD_REQUEST', 403: 'FORBIDDEN', 404: 'NOT_FOUND'}.get(response.status_code, 'SERVICE_UNAVAILABLE')
                response = JsonResponse({'error': {'code': code, 'message': 'Не вдалося виконати запит.', 'fields': {}}}, status=response.status_code)
            response['Cache-Control'] = 'no-store'
        return response
