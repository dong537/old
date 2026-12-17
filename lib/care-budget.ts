export function estimateCareBudget(base: string, extras = '', once = '') {
  function cents(input: string, optional: boolean) {
    const value=input.trim();
    if (value === '' && optional) return 0;
    if (!/^(?:\d{1,7}(?:\.\d{1,2})?|\.\d{1,2})$/.test(value)) return null;
    const amount=Number(value);
    return amount <= 9_999_999 ? Math.round(amount*100) : null;
  }
  const baseCents=cents(base,false), extraCents=cents(extras,true), onceCents=cents(once,true);
  if (baseCents===null || extraCents===null || onceCents===null) return null;
  const monthly=baseCents+extraCents;
  return {monthly,firstMonth:monthly+onceCents};
}
