import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime';
import HomePage from '../app/page';

export function renderHome() {
  return renderToStaticMarkup(React.createElement(AppRouterContext.Provider, {
    value:{refresh:()=>undefined} as never,
  },React.createElement(HomePage)));
}
