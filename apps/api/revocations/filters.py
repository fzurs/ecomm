import django_filters

from config.filters import OperatorFilterSet

from .models import RevocationRequest


class RevocationFilter(OperatorFilterSet):
    operators = {"created_at": "date"}

    # Option filters: the bare name is "any of", `__not` is "none of".
    status = django_filters.MultipleChoiceFilter(choices=RevocationRequest.Status.choices)
    status__not = django_filters.MultipleChoiceFilter(
        field_name="status", choices=RevocationRequest.Status.choices, exclude=True)

    class Meta:
        model = RevocationRequest
        fields = []
