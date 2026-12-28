import '@vue/runtime-dom'

declare module '@vue/runtime-dom' {
  interface TdHTMLAttributes {
    /** The name of the column. Shown before the value when a table becomes cards. */
    'data-label'?: string
  }
}
