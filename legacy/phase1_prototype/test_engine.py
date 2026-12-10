import unittest
from engine import assess
class Tests(unittest.TestCase):
 def test_fee(self): self.assertEqual(assess({'text':'Pay a registration fee'})['decision'],'high_risk_indicator')
 def test_empty(self): self.assertEqual(assess({})['decision'],'unresolved')
 def test_copy(self):
  e=[{'claim':'vacancy','origin':'same','stance':'supports'}]*5
  self.assertEqual(assess({'evidence':e})['claims']['vacancy']['declared_origins'],1)
 def test_identity(self):
  e=[{'claim':'company','origin':'official','stance':'supports'}]
  self.assertEqual(assess({'evidence':e})['claims']['authorization']['status'],'unresolved')
 def test_conflict(self):
  e=[{'claim':'vacancy','origin':'a','stance':'supports'},{'claim':'vacancy','origin':'b','stance':'contradicts'}]
  self.assertEqual(assess({'evidence':e})['claims']['vacancy']['status'],'conflicting')
if __name__=='__main__': unittest.main()
