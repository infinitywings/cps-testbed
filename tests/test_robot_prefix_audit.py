import copy
import unittest
from setup.robot_prefix_audit import unchanged_modeled_prefix


class PrefixAuditTests(unittest.TestCase):
    def setUp(self):
        self.prefix=[{'id':'job-65','backend':'event-service','completed_at':6160.800000000001}]

    def test_same_tick_rounding_is_not_a_new_completion(self):
        self.assertTrue(unchanged_modeled_prefix(self.prefix,self.prefix,6160.8))

    def test_extra_or_replaced_modeled_completion_rejected(self):
        extra=copy.deepcopy(self.prefix[0]);extra['id']='job-66'
        self.assertFalse(unchanged_modeled_prefix(self.prefix+[extra],self.prefix,6160.8))
        self.assertFalse(unchanged_modeled_prefix([extra],self.prefix,6160.8))

    def test_real_late_completion_rejected_even_with_matching_prefix(self):
        late=copy.deepcopy(self.prefix);late[0]['completed_at']+=.1
        self.assertFalse(unchanged_modeled_prefix(late,late,6160.8))

    def test_native_completion_does_not_modify_modeled_prefix(self):
        native={'id':'job-66','backend':'isaac-ros2','completed_at':6234.0}
        self.assertTrue(unchanged_modeled_prefix(self.prefix+[native],self.prefix,6160.8))


if __name__=='__main__':unittest.main()
