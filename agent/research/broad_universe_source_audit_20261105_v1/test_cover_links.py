"""Run with bundled Python directly; uses only synthetic filing fragments."""
from link_covers import linked_securities


def run():
    context='<xbrli:context id="a"><xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">123</xbrli:identifier></xbrli:entity></xbrli:context>'
    same=context+'<table><tr><td><ix:nonnumeric name="dei:Security12bTitle" contextref="other">Class B Common Stock</ix:nonnumeric></td><td><ix:nonnumeric name="dei:TradingSymbol" contextref="a">XYZ.B</ix:nonnumeric></td></tr></table>'
    r=linked_securities(same.encode())[0]
    assert r['entity']['ciks']==['0000000123'] and r['titles']==['Class B Common Stock'] and r['title_link']=='same_security_table_row'
    separate=context+'<table><tr><td><ix:nonnumeric name="dei:Security12bTitle" contextref="other">Class A Common Stock</ix:nonnumeric></td></tr><tr><td><ix:nonnumeric name="dei:TradingSymbol" contextref="a">XYZ.B</ix:nonnumeric></td></tr></table>'
    assert linked_securities(separate.encode())[0]['titles']==[]
    absent='<ix:nonnumeric name="dei:TradingSymbol" contextref="not_here">XYZ</ix:nonnumeric>'
    assert linked_securities(absent.encode())[0]['entity']=={}
    print('3 cover linkage cases passed')


if __name__=='__main__':run()
