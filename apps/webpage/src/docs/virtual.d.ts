// What the integration (integration.ts) points at: the files of the site that is being built.
declare module 'virtual:site' {
  const site: import('./sites').Site;
  export default site;
}

declare module 'virtual:pictures' {
  /** By the name in `<!-- picture: NAME -->`: makes the picture of the list between that comment and `<!-- /picture -->`. */
  const pictures: Readonly<Record<string, (list: string) => string>>;
  export default pictures;
}
