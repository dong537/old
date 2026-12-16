import { formatNationalOfficialFacts } from '@/lib/national-official-facts';
import type { NationalOfficialFact } from '@/lib/national-official-types';

export function NationalOfficialFacts({ facts }: { facts: readonly NationalOfficialFact[] }) {
  if (facts.length === 0) return null;
  return <dl aria-label="原文补充资料" className="detail-facts-grid">
    {formatNationalOfficialFacts(facts).map(fact => <div key={fact.key} data-official-fact={fact.key} className="min-w-0">
      <dt className="text-sub">{fact.label}</dt>
      <dd className="m-0 whitespace-pre-line break-words text-body">{fact.value}</dd>
    </div>)}
  </dl>;
}
