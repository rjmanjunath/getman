"""Claim SQL acquisition V5 constructor compatibility fix."""

from services.driver_claim_sql_acquisition_v4_candidate import (
    ClaimSQLAcquisitionV4, SPECS, number
)

class ClaimSQLAcquisitionV5(ClaimSQLAcquisitionV4):
    def __init__(self,context,task_id,actor_user_id):
        super().__init__(context,task_id,actor_user_id)
        self._actor_user_id=number(actor_user_id)
