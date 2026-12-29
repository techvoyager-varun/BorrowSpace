// Vite's development client connects to the local hot-reload server.
// The static HTML and the production build disable all such connections.
export default {
  plugins: [{
    name: 'allow-local-hot-reload',
    apply: 'serve',
    transformIndexHtml(html) {
      return html.replace("connect-src 'none'", "connect-src 'self' ws://localhost:* ws://127.0.0.1:*")
    },
  }],
}
