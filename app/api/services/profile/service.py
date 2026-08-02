from sqlalchemy.orm import Session
from api.models import CalendarProfile as ProfileModel
from api.schemas import Profile


class ProfileService:
    def __init__(self, db: Session):
        self.db = db

    def list_profiles(self):
        return self.db.query(ProfileModel).all()

    def get_profile(self, profile_id: str) -> Profile:
        response = (
            self.db.query(ProfileModel).filter(ProfileModel.id == profile_id).first()
        )
        if not response:
            return None  # type: ignore
        return Profile.model_validate(response)
