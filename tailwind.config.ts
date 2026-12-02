import type { Config } from 'tailwindcss';

export default {
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // 红白门户主题；证据等级与风险状态保持各自语义。
        brand: { DEFAULT: '#CF1322', dark: '#A80F1C', tint: '#FCF3F1', line: '#EBC8CB', ink: '#8F1923' },
        ink: '#333333', body: '#555555', sub: '#707070', page: '#FFFFFF', line: '#E5E2DF', hair: '#EFECEA',
        gradeA: { DEFAULT: '#1B6E4E', bg: '#E6F4EC' },
        gradeB: { DEFAULT: '#24589E', bg: '#E9F0FA' },
        gradeC: { DEFAULT: '#4A5560', bg: '#EDF0F2' },
        gradeD: { DEFAULT: '#8A5A00', bg: '#FFF4DC', soft: '#FFF9EE', line: '#E8C583' },
        risk: { DEFAULT: '#A1260D', bg: '#FCECEA', line: '#F1C2B9' },
        official: { DEFAULT: '#54479B', bg: '#EFECFA' },
        caution: { DEFAULT: '#8A5410', bg: '#FFF8EA', line: '#E9C794' },
      },
      fontFamily: { sans: ['-apple-system', 'BlinkMacSystemFont', 'PingFang SC', 'Microsoft YaHei', 'Noto Sans SC', 'sans-serif'] },
      maxWidth: { site: '1280px' },
      boxShadow: {
        card: 'none',
        lift: 'none',
      },
      borderRadius: { card: '2px' },
    },
  },
  plugins: [],
} satisfies Config;
