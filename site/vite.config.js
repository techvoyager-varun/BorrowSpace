// Set only a reviewed HTTPS origin here. No environment or page parameter
// can enable reporting. An empty origin keeps both the client and CSP off.
export const counterOrigin = 'https://borrow-space-counts.borrowspace-analytics.workers.dev'

export function siteConfig(origin) {
  if (origin && !/^https:\/\/(?:[a-z0-9-]+\.)+[a-z]+$/.test(origin)) {
    throw new Error('Expected an HTTPS counter origin without a path')
  }
  const endpoint = origin ? origin + '/v1/count' : ''
  return {
    define: { __COUNTER_URL__: JSON.stringify(endpoint) },
    plugins: [{
      name: 'website-connection-policy',
      transformIndexHtml(html, context) {
        if (context.server) {
          return html.replace("connect-src 'none'", "connect-src 'self' ws://localhost:* ws://127.0.0.1:*")
        }
        return endpoint ? html.replace("connect-src 'none'", 'connect-src ' + endpoint) : html
      },
    }],
  }
}

export default ({ command }) => siteConfig(command === 'build' ? counterOrigin : '')
