
import unittest

from services.authorization_models_candidate import Role, VendorStatus
from services.role_policy_candidate import evaluate_role_scope


class RolePolicyTests(unittest.TestCase):

    def evaluate(self, role, **kwargs):
        defaults = dict(
            operation_code="DEVICE_READ",
            permission_granted=True,
            device_granted=True,
            field_granted=True,
        )
        defaults.update(kwargs)
        return evaluate_role_scope(role, **defaults)

    def test_01_admin_access(self):
        self.assertTrue(self.evaluate(Role.ADMIN).allowed)

    def test_02_admin_financial_access(self):
        self.assertTrue(self.evaluate(
            Role.ADMIN, operation_code="PAYOUT"
        ).allowed)

    def test_03_subadmin_explicit_delegation(self):
        self.assertTrue(self.evaluate(Role.SUBADMIN).allowed)

    def test_04_subadmin_without_permission(self):
        self.assertFalse(self.evaluate(
            Role.SUBADMIN, permission_granted=False
        ).allowed)

    def test_05_subadmin_without_device(self):
        self.assertFalse(self.evaluate(
            Role.SUBADMIN, device_granted=False
        ).allowed)

    def test_06_subadmin_without_field(self):
        self.assertFalse(self.evaluate(
            Role.SUBADMIN, field_granted=False
        ).allowed)

    def test_07_subadmin_financial_denial(self):
        self.assertFalse(self.evaluate(
            Role.SUBADMIN, operation_code="PAYOUT"
        ).allowed)

    def test_08_vendor_own_resource(self):
        self.assertTrue(self.evaluate(
            Role.VENDOR, is_own_vendor=True
        ).allowed)

    def test_09_vendor_other_resource_denied(self):
        self.assertFalse(self.evaluate(
            Role.VENDOR, is_own_vendor=False
        ).allowed)

    def test_10_vendor_new_operation_approved(self):
        self.assertTrue(self.evaluate(
            Role.VENDOR,
            is_own_vendor=True,
            is_new_operation=True,
            vendor_status=VendorStatus.APPROVED,
            vendor_operational_enabled=True,
        ).allowed)

    def test_11_vendor_pending_denied(self):
        self.assertFalse(self.evaluate(
            Role.VENDOR,
            is_own_vendor=True,
            is_new_operation=True,
            vendor_status=VendorStatus.PENDING,
            vendor_operational_enabled=True,
        ).allowed)

    def test_12_vendor_operational_disabled(self):
        self.assertFalse(self.evaluate(
            Role.VENDOR,
            is_own_vendor=True,
            is_new_operation=True,
            vendor_status=VendorStatus.APPROVED,
            vendor_operational_enabled=False,
        ).allowed)

    def test_13_vendor_existing_resource_access(self):
        self.assertTrue(self.evaluate(
            Role.VENDOR,
            is_own_vendor=True,
            is_new_operation=False,
            vendor_status=VendorStatus.SUSPENDED,
            vendor_operational_enabled=False,
        ).allowed)

    def test_14_driver_assigned_gas_task(self):
        self.assertTrue(self.evaluate(
            Role.DRIVER, assigned_gas_task=True
        ).allowed)

    def test_15_driver_unassigned_task_denied(self):
        self.assertFalse(self.evaluate(
            Role.DRIVER, assigned_gas_task=False
        ).allowed)

    def test_16_technician_assigned_service_task(self):
        self.assertTrue(self.evaluate(
            Role.TECHNICIAN, assigned_service_task=True
        ).allowed)

    def test_17_technician_unassigned_task_denied(self):
        self.assertFalse(self.evaluate(
            Role.TECHNICIAN, assigned_service_task=False
        ).allowed)

    def test_18_competitor_bid_restricted(self):
        self.assertFalse(self.evaluate(
            Role.VENDOR,
            is_own_vendor=True,
            requested_field_categories=("COMPETITOR_BID",),
        ).allowed)

    def test_19_driver_financial_restricted(self):
        self.assertFalse(self.evaluate(
            Role.DRIVER,
            assigned_gas_task=True,
            requested_field_categories=("DRIVER_FINANCIAL",),
        ).allowed)

    def test_20_admin_only_blacklisting(self):
        self.assertFalse(self.evaluate(
            Role.VENDOR,
            operation_code="BLACKLIST",
            is_own_vendor=True,
        ).allowed)

    def test_21_invalid_role(self):
        self.assertFalse(self.evaluate(
            "ADMIN"
        ).allowed)

    def test_22_invalid_boolean(self):
        self.assertFalse(self.evaluate(
            Role.VENDOR,
            permission_granted=1,
        ).allowed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
