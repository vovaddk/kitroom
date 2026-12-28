from django.urls import include, path, re_path
from rest_framework.routers import SimpleRouter

from kitroom.core import reports, spa
from kitroom.equipment import views as equipment
from kitroom.leaving import views as leaving
from kitroom.people import views as people
from kitroom.stocktakes import views as stocktakes
from kitroom.tickets import views as tickets

router = SimpleRouter()
router.register("tokens", people.TokenViewSet, basename="token")
router.register("people", people.PersonViewSet, basename="person")
router.register("sites", people.SiteViewSet, basename="site")
router.register("categories", equipment.CategoryViewSet, basename="category")
router.register("models", equipment.AssetModelViewSet, basename="model")
router.register("locations", equipment.LocationViewSet, basename="location")
router.register("assets", equipment.AssetViewSet, basename="asset")
router.register("assignments", equipment.AssignmentViewSet, basename="assignment")
router.register("my/kit", equipment.MyKitViewSet, basename="my-kit")
router.register("imports", equipment.ImportViewSet, basename="import")
router.register("tickets", tickets.TicketViewSet, basename="ticket")
router.register("attachments", tickets.AttachmentViewSet, basename="attachment")
router.register("sla", tickets.SlaPolicyViewSet, basename="sla")
router.register("offboardings", leaving.OffboardingViewSet, basename="offboarding")
router.register("stocktakes", stocktakes.StocktakeViewSet, basename="stocktake")

api = [
    path("session/", people.SessionView.as_view()),
    path("session/login/", people.LoginView.as_view()),
    path("session/logout/", people.LogoutView.as_view()),
    path("session/password/", people.PasswordView.as_view()),
    path("invitations/inspect/", people.InvitationInspectView.as_view()),
    path("invitations/accept/", people.InvitationAcceptView.as_view()),
    path("reports/desk/", reports.DeskView.as_view()),
    path("reports/reliability/", reports.ReliabilityView.as_view()),
    path("reports/ledger/", reports.LedgerView.as_view()),
    *router.urls,
]

urlpatterns = [
    path("api/", include(api)),
    path("healthz", spa.health),
    # Every other address belongs to the interface, which has its own router.
    re_path(r"^(?!api/|static/).*$", spa.index),
]
