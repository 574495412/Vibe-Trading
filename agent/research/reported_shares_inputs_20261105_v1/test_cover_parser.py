import unittest
from .check_original_covers import parse


class CoverParserTests(unittest.TestCase):
    def example(self, fact, dimensional=''):
        return ('''<html><xbrli:context id="c"><xbrli:entity><xbrli:identifier>0001</xbrli:identifier>'''
                + dimensional + '''</xbrli:entity><xbrli:period><xbrli:instant>2023-01-20</xbrli:instant></xbrli:period></xbrli:context>
                <xbrli:unit id="s"><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unit>'''
                + fact + '</html>').encode()

    def test_scale_and_excluded_inline_text(self):
        body = self.example('''<ix:nonfraction name="dei:EntityCommonStockSharesOutstanding" contextref="c" unitref="s" scale="3" format="ixt:num-dot-decimal">1,250<ix:exclude>note1</ix:exclude></ix:nonfraction>''')
        result = parse(body)[0]
        self.assertEqual(result['value'], '1250000')
        self.assertEqual(result['context']['instant'], '2023-01-20')
        self.assertEqual(result['unit_measures'], ['xbrli:shares'])

    def test_class_dimension_preserved(self):
        body = self.example('''<ix:nonfraction name="dei:EntityCommonStockSharesOutstanding" contextref="c" unitref="s">100</ix:nonfraction>''',
                            '<xbrli:segment><xbrldi:explicitMember dimension="us-gaap:StatementClassOfStockAxis">firm:ClassA</xbrldi:explicitMember></xbrli:segment>')
        self.assertEqual(parse(body)[0]['context']['dimensions'],
                         [{'axis': 'us-gaap:StatementClassOfStockAxis', 'member': 'firm:ClassA'}])

    def test_unsupported_word_transform_remains_unknown(self):
        body = self.example('''<ix:nonfraction name="dei:EntityCommonStockSharesOutstanding" contextref="c" unitref="s" format="ixt-sec:numwordsen">one</ix:nonfraction>''')
        result = parse(body)[0]
        self.assertIsNone(result['value'])
        self.assertEqual(result['parse_error'], 'unsupported_numeric_transform')


if __name__ == '__main__': unittest.main()
