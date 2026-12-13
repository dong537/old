import * as migration_20261211_124123_initial_news from './20261211_124123_initial_news';
import * as migration_20261212_191131_institution_knowledge_and_content_kind from './20261212_191131_institution_knowledge_and_content_kind';

export const migrations = [
  {
    up: migration_20261211_124123_initial_news.up,
    down: migration_20261211_124123_initial_news.down,
    name: '20261211_124123_initial_news',
  },
  {
    up: migration_20261212_191131_institution_knowledge_and_content_kind.up,
    down: migration_20261212_191131_institution_knowledge_and_content_kind.down,
    name: '20261212_191131_institution_knowledge_and_content_kind'
  },
];
