from sqlalchemy.orm import Session
from api.models import User, CalendarProfile as ProfileModel
from api.schemas import Profile


class ProfileService:
    def __init__(self, db: Session):
        self.db = db

    def list_profiles(self, user: User):
        return self.db.query(ProfileModel).filter(ProfileModel.user_id == user.id).all()

    def get_profile(self, profile_id: str, user: User) -> Profile:
        response = (
            self.db.query(ProfileModel)
            .filter(ProfileModel.id == profile_id, ProfileModel.user_id == user.id)
            .first()
        )
        if not response:
            return None  # type: ignore
        return Profile.model_validate(response)
