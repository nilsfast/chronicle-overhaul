from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from api.services.profile.tasks import sync_profile
from api.core.auth import get_current_active_user, auth_responses
from api.db.session import get_db
from api.models import CalendarProfile as ProfileModel, CalendarSource, Calendar, User
from api.schemas import ProfileCreate, Source, ProfileReadShort, SourceCreate, Profile


def _get_profile_or_404(profile_id: str, user: User, db: Session) -> ProfileModel:
    profile = (
        db.query(ProfileModel)
        .options(joinedload(ProfileModel.calendar_sources))
        .filter(ProfileModel.id == profile_id, ProfileModel.user_id == user.id)
        .first()
    )
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found"
        )
    return profile


def _get_owned_calendar_or_404(calendar_id: str, user: User, db: Session) -> Calendar:
    calendar = (
        db.query(Calendar)
        .filter(Calendar.id == calendar_id, Calendar.owner_id == user.id)
        .first()
    )
    if not calendar:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Calendar not found"
        )
    return calendar


def _get_source_or_404(
    user: User, profile_id: str, source_id: str, db: Session
) -> CalendarSource:
    source = (
        db.query(CalendarSource)
        .join(ProfileModel)
        .filter(
            CalendarSource.id == source_id,
            ProfileModel.id == profile_id,
            ProfileModel.user_id == user.id,
        )
        .first()
    )
    if not source:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Source not found"
        )
    return source


profile_router = APIRouter(responses=auth_responses)


@profile_router.get(
    "", response_model=list[ProfileReadShort], operation_id="list_profiles"
)
def list_profiles(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(ProfileModel)
        .options(joinedload(ProfileModel.calendar_sources))
        .filter(ProfileModel.user_id == current_user.id)
        .all()
    )


@profile_router.get("/{profile_id}", response_model=Profile, operation_id="get_profile")
def get_profile(
    profile_id: str,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return _get_profile_or_404(profile_id, user, db)


@profile_router.post(
    "",
    response_model=ProfileReadShort,
    status_code=status.HTTP_201_CREATED,
    operation_id="create_profile",
)
def create_profile(
    profile_data: ProfileCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    new_profile = ProfileModel(
        user_id=current_user.id,
        name=profile_data.name,
        main_calendar_id=profile_data.main_calendar_id,
    )
    db.add(new_profile)
    db.commit()
    db.refresh(new_profile)
    return new_profile


@profile_router.delete(
    "/{profile_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="delete_profile",
)
def delete_profile(
    profile_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, current_user, db)
    db.delete(profile)
    db.commit()


@profile_router.put(
    "/{profile_id}", response_model=ProfileReadShort, operation_id="update_profile"
)
def update_profile(
    profile_id: str,
    profile_data: ProfileCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, current_user, db)
    profile.name = profile_data.name
    profile.main_calendar_id = profile_data.main_calendar_id
    db.commit()
    db.refresh(profile)
    return profile


@profile_router.get(
    "/{profile_id}/source",
    response_model=list[Source],
    operation_id="list_profile_sources",
)
def list_profile_sources(
    profile_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, current_user, db)
    return profile.calendar_sources


@profile_router.post(
    "/{profile_id}/source",
    status_code=status.HTTP_201_CREATED,
    operation_id="add_profile_source",
    response_model=Source,
)
def add_profile_source(
    profile_id: str,
    source_data: SourceCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, current_user, db)
    calendar = _get_owned_calendar_or_404(source_data.calendar_id, current_user, db)

    new_source = CalendarSource(
        profile_id=profile.id, calendar_id=calendar.id, ruleset=[]
    )
    db.add(new_source)
    db.commit()
    db.refresh(new_source)
    return new_source


@profile_router.delete(
    "/{profile_id}/source/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="delete_profile_source",
)
def delete_profile_source(
    profile_id: str,
    source_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    source = _get_source_or_404(current_user, profile_id, source_id, db)
    db.delete(source)
    db.commit()


@profile_router.post(
    "/{profile_id}/sync",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="sync_profile",
)
def request_sync_profile(
    profile_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(profile_id, current_user, db)
    profile_data = Profile.model_validate(profile).model_dump()
    sync_profile.delay(profile_data)
