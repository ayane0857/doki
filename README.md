# DOSSOK ウェブサイト

土器の実測図から満水容量と器壁体積を推定する [DOSSOK](https://github.com/ayane0857/doki/tree/master) の紹介サイトです。この `pages` ブランチでは Astro でトップページと日本語の操作ガイドを作成しています。

## ローカルで確認する

`package.json` の Node.js 要件を満たす環境で pnpm を使います。

```sh
pnpm install --frozen-lockfile
pnpm exec astro dev --background
```

[トップページ](http://localhost:4321/) と [ドキュメント](http://localhost:4321/document/) を開きます。サーバーの状態確認、ログ表示、停止には以下のコマンドを使います。

```sh
pnpm exec astro dev status
pnpm exec astro dev logs
pnpm exec astro dev stop
```

## ビルドと公開

`pnpm build` の出力先は `dist/` です。アプリのビルド済みファイルが同じディレクトリにある場合は、サイト用の出力先を分けてください。

```sh
pnpm build --outDir .astro/site
pnpm exec astro preview --outDir .astro/site
```

`pages` ブランチへのプッシュで [GitHub Pages のワークフロー](.github/workflows/deploy.yml) が実行されます。

ビルド時に公開ページの URL を [sitemap.xml](https://doki.ayane0857.net/sitemap.xml) にまとめます。[robots.txt](src/pages/robots.txt.ts) と各ページの `<head>` から参照できます。[astro.config.mjs](astro.config.mjs) で公開 URL と旧パス `/Document/` から `/document/` への転送を設定しています。

## 編集箇所

- [トップページ](src/pages/index.astro)
- [操作ガイド](src/pages/document) と [目次・ページ送り](src/layouts/DocsLayout.astro)
- [配布先の URL](src/site.ts) と [インストール手順](src/pages/document/install.md)

## 画像について

[土器のロゴ](public/favicon.svg) から書き出した [ICO ファイル](public/favicon.ico) を [Windows 版のアイコン](https://github.com/ayane0857/doki/blob/master/src/doki/gui/doki.ico) と共通で使っています。フォントとアイコンのライセンスは [THIRD_PARTY_LICENSES.txt](public/THIRD_PARTY_LICENSES.txt) に記載しています。

[計算結果](src/assets/images/application.png) と [輪郭プレビュー](src/assets/images/contours.png) は v0.1.13 のソースから起動した GUI で撮影しました。[実測図と目盛りのサンプル](https://github.com/ayane0857/doki/tree/v0.1.13/tests/fixtures) を使い、線長 436 px に対して実寸 100 mm を指定しています。
