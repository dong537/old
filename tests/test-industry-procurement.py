import unittest
from urllib.parse import parse_qs, urlsplit

from lxml import html

from scripts.industry_chain import procurement


EXAMPLE = 'https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202611/t20261105_27627779.htm'
SEARCH = 'https://search.ccgp.gov.cn/bxsearch?page_index=1&kw=养老'


class ProcurementTest(unittest.TestCase):
    def test_search_is_scoped_to_keyword_and_date(self):
        urls = procurement.search_urls('https://www.ccgp.gov.cn/', ['养老', ' 养老 ', '无障碍&设备', ''], '2026-11-01', '2026-11-10')
        self.assertEqual(2, len(urls))
        self.assertEqual(('https', 'search.ccgp.gov.cn', '/bxsearch'), urlsplit(urls[0])[:3])
        params = parse_qs(urlsplit(urls[1]).query)
        self.assertEqual(['无障碍&设备'], params['kw'])
        self.assertEqual(['2026:11:01'], params['start_time'])
        self.assertEqual(['2026:11:10'], params['end_time'])
        self.assertEqual(['1'], params['page_index'])
        with self.assertRaises(ValueError):
            procurement.search_urls('https://www.ccgp.gov.cn/', ['养老'], '2026-11-10', '2026-11-01')

    def test_results_and_pagination_stay_on_expected_paths(self):
        page = html.fromstring('''<html><body>
          <a href="https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202611/t20261101_1.htm">推荐</a>
          <ul class="list vT-srch-result-list-bid">
            <li><a href="http://www.ccgp.gov.cn/cggg/dfgg/gkzb/202611/t20261105_27627779.htm?utm_source=listing">项目</a></li>
            <li><a href="//www.ccgp.gov.cn/cggg/dfgg/gkzb/202611/t20261105_27627779.htm">重复</a></li>
            <li><a href="https://example.org/cggg/dfgg/gkzb/202611/t20261105_27627779.htm">外链</a></li>
            <li><a href="//www.ccgp.gov.cn/cggg/dfgg/gzgg/202611/t20261105_12.htm">更正公告</a></li>
          </ul>
          <a rel="next" href="?page_index=2&amp;kw=其他">下一页</a>
          <a rel="next" href="?page_index=3&amp;kw=养老">下一页</a>
          <a rel="next" href="?page_index=2&amp;kw=养老">下一页</a>
        </body></html>''')
        self.assertEqual([EXAMPLE], procurement.result_links(page, SEARCH))
        self.assertEqual('https://search.ccgp.gov.cn/bxsearch?page_index=2&kw=养老', procurement.next_page(page, SEARCH))
        self.assertEqual([], procurement.result_links(page, 'https://example.org/bxsearch'))

    def test_tender_keeps_documented_facts_and_omits_contacts(self):
        page = html.fromstring('''<html><body>
          <div class="vF_detail_header"><h2>养老设备采购招标公告</h2></div>
          <span class="vF_detail_time">2026年11月05日 16:10</span>
          <div class="vF_detail_content">
            <table>
              <tr><td>采购项目名称</td><td>养老设备采购</td></tr>
              <tr><td>行政区域</td><td>深圳市</td><td>采购单位</td><td>样例机构</td></tr>
              <tr><td>项目联系人</td><td>某联系人</td><td>项目联系电话</td><td>13800000000</td></tr>
            </table>
            <p>项目编号：ABC-010</p>
            <p>预算金额：20.0000 万元（人民币）</p>
            <p>提交投标文件截止时间：2026年11月28日 09点00分</p>
          </div>
        </body></html>''')
        self.assertEqual({
            'name': '养老设备采购', 'publishedAt': '2026-11-05', 'projectNumber': 'ABC-010',
            'region': '深圳市', 'amount': '20.0000 万元（人民币）', 'endDate': '2026-11-28', 'status': 'tender',
        }, procurement.announcement(page, EXAMPLE))

    def test_award_amount_is_distinct_from_budget(self):
        page = html.fromstring('''<html><body>
          <div class="vF_detail_header"><h2>辅具租赁项目成交公告</h2></div>
          <table>
            <tr><td>预算金额</td><td>￥30.0000 万元（人民币）</td></tr>
            <tr><td>总成交金额</td><td>￥25.3000 万元（人民币）</td></tr>
          </table>
        </body></html>''')
        url = 'https://www.ccgp.gov.cn/cggg/dfgg/cjgg/202611/t20261110_12.htm'
        self.assertEqual({
            'name': '辅具租赁项目成交公告', 'publishedAt': '2026-11-10',
            'amount': '￥25.3000 万元（人民币）', 'status': 'award',
        }, procurement.announcement(page, url))
        self.assertIsNone(procurement.announcement(page, url.replace('/202611/', '/202612/')))
        self.assertIsNone(procurement.announcement(html.fromstring('<h1>站点访问提示</h1>'), url))


if __name__ == '__main__':
    unittest.main()
