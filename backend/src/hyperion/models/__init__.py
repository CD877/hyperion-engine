from hyperion.auth.models import User
from hyperion.db import Base
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.excluded_game import ExcludedGame
from hyperion.models.game_achievement_pct import GameAchievementPct
from hyperion.models.owned_game import OwnedGame
from hyperion.models.platform_identity import PlatformIdentity
from hyperion.models.player_summary import PlayerSummary
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.models.playtime_snapshot import PlaytimeSnapshot
from hyperion.models.recommendation_feedback import RecommendationFeedback

__all__ = [
    "Base",
    "CatalogGame",
    "ExcludedGame",
    "GameAchievementPct",
    "OwnedGame",
    "PlatformIdentity",
    "PlayerUnlock",
    "PlayerSummary",
    "PlaytimeSnapshot",
    "RecommendationFeedback",
]

from hyperion.models.achievement_sync_coverage import AchievementSyncCoverage
from hyperion.models.catalog_feature import CatalogFeature
from hyperion.models.catalog_igdb_platform import CatalogIgdbPlatform
from hyperion.models.console_title_metadata import ConsoleTitleMetadata
from hyperion.models.data_version import CatalogVersion, UserDataVersion
from hyperion.models.favourite import (
    UserFavouriteDuelRow,
    UserFavouritePassRow,
    UserFavouriteRow,
    UserFavouriteShelfSkipRow,
)
from hyperion.models.game_identity import (
    CatalogGameIdentity,
    HyperionGame,
    HyperionProviderRef,
    HyperionRelease,
)
from hyperion.models.gog import GogConnection, GogEvidence, GogStream
from hyperion.models.library_membership import CurrentLibraryMembership, LibraryMembershipSnapshot
from hyperion.models.profile_snapshot import ProfileSnapshotRow, ProfileSourceFeature
from hyperion.models.psn import PsnConnection, PsnEvidence, PsnSourceIdentity, PsnStream
from hyperion.models.recommendation_event import (
    ActivityObservation,
    RecommendationEvent,
    RecommendationObservationLink,
)
from hyperion.models.recommendation_run import (
    GenerationClaim,
    RecommendationCandidateFeature,
    RecommendationImpression,
    RecommendationRequest,
    RecommendationRun,
)
from hyperion.models.sync_job import SyncJob, SyncRequest
from hyperion.models.user_game_state import UserGameStateRow
from hyperion.models.user_preference import UserPreference
from hyperion.models.xbox import (
    XboxConnection,
    XboxEvidence,
    XboxReaderCredential,
    XboxStream,
)

__all__ += [
    "PsnConnection",
    "PsnEvidence",
    "PsnStream",
    "PsnSourceIdentity",
    "HyperionGame",
    "CatalogGameIdentity",
    "HyperionRelease",
    "HyperionProviderRef",
    "User",
    "AchievementSyncCoverage",
    "CatalogFeature",
    "CatalogIgdbPlatform",
    "ConsoleTitleMetadata",
    "UserDataVersion",
    "CatalogVersion",
    "SyncJob",
    "SyncRequest",
    "ProfileSnapshotRow",
    "ProfileSourceFeature",
    "LibraryMembershipSnapshot",
    "CurrentLibraryMembership",
    "UserPreference",
    "UserFavouriteDuelRow",
    "UserFavouritePassRow",
    "UserFavouriteRow",
    "UserFavouriteShelfSkipRow",
    "UserGameStateRow",
    "RecommendationRun",
    "RecommendationRequest",
    "RecommendationImpression",
    "RecommendationCandidateFeature",
    "GenerationClaim",
    "ActivityObservation",
    "RecommendationEvent",
    "RecommendationObservationLink",
    "XboxConnection",
    "XboxEvidence",
    "XboxReaderCredential",
    "XboxStream",
    "GogConnection",
    "GogEvidence",
    "GogStream",
]
