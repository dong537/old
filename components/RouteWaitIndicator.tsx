export function RouteWaitIndicator() {
  return <div className="portal-route-progress" role="status">
    <span className="sr-only">正在打开页面</span>
    <span className="route-wait-line" aria-hidden="true" />
    <span className="route-wait-label" aria-hidden="true"><span className="route-wait-dot" />正在打开页面</span>
  </div>;
}
