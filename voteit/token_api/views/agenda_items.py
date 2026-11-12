from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.response import Response

from voteit.agenda.models import AgendaItem
from voteit.agenda.rest_api.serializers import AgendaItemListSerializer
from voteit.agenda.rest_api.serializers import AgendaItemSerializer
from voteit.agenda.statemachines import AgendaItemStateMachine
from voteit.token_api import register_meeting_api
from voteit.token_api.base import MeetingApiBaseViewSet
from voteit.token_api.filters import AgendaItemFilterSet


@register_meeting_api("agenda-items")
class AgendaItemsView(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    MeetingApiBaseViewSet,
):
    """
    Read-only view of the agenda for the meeting associated with the API key.

    Authenticate with `Api-Key <key>` in the `Authorization` header.
    Private agenda items are never exposed — they're moderator-only drafts.

    **Scopes**

    | Action   | Required scope                              |
    |----------|---------------------------------------------|
    | list     | `agenda_items.list` or `agenda_items.*`     |
    | retrieve | `agenda_items.retrieve` or `agenda_items.*` |
    | ongoing  | `agenda_items.ongoing` or `agenda_items.*`  |

    **Query params (list)**

    - `state` — e.g. `?state=ongoing`. One of `upcoming`, `ongoing`, `closed` or
      `archived`. Separate values with commas to match any of them
      (`?state=ongoing,upcoming`). Invalid values return 400.

    **The agenda item being handled right now**

    `GET /ongoing/` returns the items in state `ongoing`, ordered by `order`. It
    is a list, not a single object: nothing in VoteIT enforces that only one item
    is ongoing at a time, so it can hold zero, one or several. Normally one.

    It is named after the state it returns rather than "current", which in VoteIT
    refers to `Room.agenda_item` — the moderator-driven pointer the frontend
    renders, which is per room and not exposed here.
    """

    token_api_scope = "agenda_items"
    queryset = AgendaItem.objects.none()
    serializer_class = AgendaItemListSerializer
    detail_serializer_class = AgendaItemSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_class = AgendaItemFilterSet

    def get_queryset(self):
        if api_key := getattr(self.request, "meeting_api_key", None):
            # The token API runs no rules checks, so this queryset is the whole
            # visibility gate. Excluding private matches what a participant sees.
            return (
                AgendaItem.objects.filter(meeting_id=api_key.meeting_id)
                .exclude(state=AgendaItemStateMachine.private.value)
                .with_related_modified()
            )
        return AgendaItem.objects.none()

    def get_serializer_class(self):
        if self.action == "retrieve":
            return self.detail_serializer_class
        return super().get_serializer_class()

    @action(detail=False, methods=["get"])
    def ongoing(self, request):
        """
        The agenda items in state `ongoing`, ordered by `order`. Always a list.
        """
        # Deliberately not filter_queryset(): query params mustn't widen this.
        qs = self.get_queryset().filter(state=AgendaItemStateMachine.ongoing.value)
        serializer = self.get_serializer(qs.order_by("order"), many=True)
        return Response(serializer.data)
