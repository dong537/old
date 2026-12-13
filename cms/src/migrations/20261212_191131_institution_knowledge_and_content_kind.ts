import { MigrateUpArgs, MigrateDownArgs, sql } from '@payloadcms/db-postgres'

export async function up({ db, payload, req }: MigrateUpArgs): Promise<void> {
  await db.execute(sql`
   CREATE TYPE "public"."enum_news_content_kind" AS ENUM('knowledge', 'news', 'product');
  CREATE TYPE "public"."enum__news_v_version_content_kind" AS ENUM('knowledge', 'news', 'product');
  CREATE TYPE "public"."enum_institution_knowledge_source_date_kind" AS ENUM('published', 'effective', 'observed', 'unknown');
  CREATE TYPE "public"."enum_institution_knowledge_verification_status" AS ENUM('needs_review', 'verified', 'rejected');
  CREATE TABLE "institution_knowledge" (
      "id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
      "knowledge_key" varchar NOT NULL,
      "institution_name" varchar NOT NULL,
      "institution_id" varchar,
      "fact_key" varchar NOT NULL,
      "fact_value" varchar NOT NULL,
      "source_name" varchar NOT NULL,
      "source_url" varchar,
      "source_page" varchar,
      "source_date_kind" "enum_institution_knowledge_source_date_kind" DEFAULT 'unknown' NOT NULL,
      "source_date" timestamp(3) with time zone,
      "verification_status" "enum_institution_knowledge_verification_status" DEFAULT 'needs_review' NOT NULL,
      "verification_note" varchar,
      "reference_id" uuid NOT NULL,
      "updated_at" timestamp(3) with time zone DEFAULT now() NOT NULL,
      "created_at" timestamp(3) with time zone DEFAULT now() NOT NULL
  );

  ALTER TABLE "news" ADD COLUMN "seed_key" varchar;
  ALTER TABLE "news" ADD COLUMN "content_kind" "enum_news_content_kind" DEFAULT 'news';
  ALTER TABLE "news_rels" ADD COLUMN "institution_knowledge_id" uuid;
  ALTER TABLE "_news_v" ADD COLUMN "version_seed_key" varchar;
  ALTER TABLE "_news_v" ADD COLUMN "version_content_kind" "enum__news_v_version_content_kind" DEFAULT 'news';
  ALTER TABLE "_news_v_rels" ADD COLUMN "institution_knowledge_id" uuid;
  ALTER TABLE "references" ADD COLUMN "seed_key" varchar;
  ALTER TABLE "references" ADD COLUMN "content_sha256" varchar;
  ALTER TABLE "payload_locked_documents_rels" ADD COLUMN "institution_knowledge_id" uuid;
  ALTER TABLE "institution_knowledge" ADD CONSTRAINT "institution_knowledge_reference_id_references_id_fk" FOREIGN KEY ("reference_id") REFERENCES "public"."references"("id") ON DELETE set null ON UPDATE no action;
  CREATE UNIQUE INDEX "institution_knowledge_knowledge_key_idx" ON "institution_knowledge" USING btree ("knowledge_key");
  CREATE INDEX "institution_knowledge_reference_idx" ON "institution_knowledge" USING btree ("reference_id");
  CREATE INDEX "institution_knowledge_updated_at_idx" ON "institution_knowledge" USING btree ("updated_at");
  CREATE INDEX "institution_knowledge_created_at_idx" ON "institution_knowledge" USING btree ("created_at");
  CREATE INDEX "institutionId_verificationStatus_idx" ON "institution_knowledge" USING btree ("institution_id","verification_status");
  ALTER TABLE "news_rels" ADD CONSTRAINT "news_rels_institution_knowledge_fk" FOREIGN KEY ("institution_knowledge_id") REFERENCES "public"."institution_knowledge"("id") ON DELETE cascade ON UPDATE no action;
  ALTER TABLE "_news_v_rels" ADD CONSTRAINT "_news_v_rels_institution_knowledge_fk" FOREIGN KEY ("institution_knowledge_id") REFERENCES "public"."institution_knowledge"("id") ON DELETE cascade ON UPDATE no action;
  ALTER TABLE "payload_locked_documents_rels" ADD CONSTRAINT "payload_locked_documents_rels_institution_knowledge_fk" FOREIGN KEY ("institution_knowledge_id") REFERENCES "public"."institution_knowledge"("id") ON DELETE cascade ON UPDATE no action;
  CREATE UNIQUE INDEX "news_seed_key_idx" ON "news" USING btree ("seed_key");
  CREATE INDEX "news_rels_institution_knowledge_id_idx" ON "news_rels" USING btree ("institution_knowledge_id");
  CREATE INDEX "_news_v_version_version_seed_key_idx" ON "_news_v" USING btree ("version_seed_key");
  CREATE INDEX "_news_v_rels_institution_knowledge_id_idx" ON "_news_v_rels" USING btree ("institution_knowledge_id");
  CREATE UNIQUE INDEX "references_seed_key_idx" ON "references" USING btree ("seed_key");
  CREATE INDEX "payload_locked_documents_rels_institution_knowledge_id_idx" ON "payload_locked_documents_rels" USING btree ("institution_knowledge_id");`)
}

export async function down({ db, payload, req }: MigrateDownArgs): Promise<void> {
  await db.execute(sql`
   ALTER TABLE "institution_knowledge" DISABLE ROW LEVEL SECURITY;
  DROP TABLE "institution_knowledge" CASCADE;
  ALTER TABLE "news_rels" DROP CONSTRAINT "news_rels_institution_knowledge_fk";

  ALTER TABLE "_news_v_rels" DROP CONSTRAINT "_news_v_rels_institution_knowledge_fk";

  ALTER TABLE "payload_locked_documents_rels" DROP CONSTRAINT "payload_locked_documents_rels_institution_knowledge_fk";

  DROP INDEX "news_seed_key_idx";
  DROP INDEX "news_rels_institution_knowledge_id_idx";
  DROP INDEX "_news_v_version_version_seed_key_idx";
  DROP INDEX "_news_v_rels_institution_knowledge_id_idx";
  DROP INDEX "references_seed_key_idx";
  DROP INDEX "payload_locked_documents_rels_institution_knowledge_id_idx";
  ALTER TABLE "news" DROP COLUMN "seed_key";
  ALTER TABLE "news" DROP COLUMN "content_kind";
  ALTER TABLE "news_rels" DROP COLUMN "institution_knowledge_id";
  ALTER TABLE "_news_v" DROP COLUMN "version_seed_key";
  ALTER TABLE "_news_v" DROP COLUMN "version_content_kind";
  ALTER TABLE "_news_v_rels" DROP COLUMN "institution_knowledge_id";
  ALTER TABLE "references" DROP COLUMN "seed_key";
  ALTER TABLE "references" DROP COLUMN "content_sha256";
  ALTER TABLE "payload_locked_documents_rels" DROP COLUMN "institution_knowledge_id";
  DROP TYPE "public"."enum_news_content_kind";
  DROP TYPE "public"."enum__news_v_version_content_kind";
  DROP TYPE "public"."enum_institution_knowledge_source_date_kind";
  DROP TYPE "public"."enum_institution_knowledge_verification_status";`)
}
