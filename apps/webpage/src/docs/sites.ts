// What a site says about itself. Each site writes its own in src/site.ts; the docs read it from there as `virtual:site`.
export interface Group {
  title: string;
  pages: readonly string[];
}

export interface Site {
  name: string;
  url: string;
  repo: string;
  /** Where its logo and icons are, in public/. */
  marks: string;
  /** What a chat shows for a shared link: a picture of 1200 x 630 in public/ and what it says. */
  picture?: { src: string; alt: string };
  /** The other program, in the footer. */
  other: { title: string; href: string };
  menu: readonly Group[];
  /** The site has a page of its own at /, before the docs. */
  front?: boolean;
  /** The band of plasma stands over the footer of the docs. */
  band?: boolean;
  /** While set, the docs are not to be published: the publishing of that site leads every address there. tools/publish.sh here publishes Plasma, which does not set it. */
  offlineTo?: string;
}
