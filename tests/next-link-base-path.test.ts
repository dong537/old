import assert from 'node:assert/strict';
import test from 'node:test';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import ts from 'typescript';

function files(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap(e => e.isDirectory() ? files(join(dir, e.name)) : e.name.endsWith('.tsx') ? [join(dir, e.name)] : []);
}

test('Next Link receives logical hrefs so basePath is added exactly once', () => {
  const problems: string[] = [];
  for (const file of [...files('app'), ...files('components')]) {
    const source = ts.createSourceFile(file, readFileSync(file, 'utf8'), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
    const imports = source.statements.filter(ts.isImportDeclaration);
    const links = imports.filter(s => s.moduleSpecifier.getText(source).slice(1,-1) === 'next/link').flatMap(s => s.importClause?.name?.text ?? []);
    const alreadyPrefixed=new Set<string>();
    function collect(n:ts.Node) {
      if(ts.isVariableDeclaration(n) && ts.isIdentifier(n.name) && n.initializer
        && ts.isCallExpression(n.initializer) && n.initializer.expression.getText(source)==='sitePath') alreadyPrefixed.add(n.name.text);
      ts.forEachChild(n,collect);
    }
    collect(source);
    function visit(n: ts.Node) {
      if ((ts.isJsxOpeningElement(n) || ts.isJsxSelfClosingElement(n)) && links.includes(n.tagName.getText(source))) {
        const href = n.attributes.properties.find(p => ts.isJsxAttribute(p) && p.name.getText(source) === 'href');
        if (href && ts.isJsxAttribute(href) && (href.initializer?.getText(source).match(/\bsitePath\s*\(/) || (href.initializer && ts.isJsxExpression(href.initializer) && href.initializer.expression && ts.isIdentifier(href.initializer.expression) && alreadyPrefixed.has(href.initializer.expression.text)))) problems.push(file + ':' + (source.getLineAndCharacterOfPosition(n.getStart(source)).line + 1));
      }
      ts.forEachChild(n, visit);
    }
    visit(source);
  }
  assert.deepEqual(problems, []);
});
