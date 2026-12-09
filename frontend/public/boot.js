// Before anything is painted: the theme and the size of the letters this browser chose, so
// the page does not flash. Apart from the page because the security policy allows no inline code.
;(function () {
  var root = document.documentElement
  var read = function (key) {
    try {
      return window.localStorage.getItem(key)
    } catch {
      return null
    }
  }
  var scheme = read('mantine-color-scheme-value')
  if (scheme !== 'light' && scheme !== 'dark') {
    scheme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  }
  root.setAttribute('data-mantine-color-scheme', scheme)
  var size = read('g360-text-size')
  if (size) root.setAttribute('data-text-size', size)
})()
