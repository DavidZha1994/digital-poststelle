const devCerts = require("office-addin-dev-certs");
const CopyWebpackPlugin = require("copy-webpack-plugin");
const HtmlWebpackPlugin = require("html-webpack-plugin");
const { VueLoaderPlugin } = require('vue-loader');
const path = require('path');
const fs = require('fs');
const os = require('os');
const webpack = require('webpack');

const urls = {
  prod: {
    url: "https://digitalepoststelle.jaeger-gruppe.de:3000/",
    host: "digitalepoststelle.jaeger-gruppe.de",
    port: 3000
  },
  dev: {
    url: "https://localhost:3000/",
    host: "localhost",
    port: 3000
  }
};

async function getHttpsOptions() {
  const dev = process.env.NODE_ENV !== 'production';
  
  if (dev) {
    const possiblePaths = [
      path.join(os.homedir(), '.office-addin-dev-certs'),
      path.join(__dirname, 'office-addin-dev-certs'),
    ];

    for (const certDir of possiblePaths) {
      const keyPath = path.join(certDir, 'localhost.key');
      const certFilePath = path.join(certDir, 'localhost.crt');
      
      try {
        if (fs.existsSync(keyPath) && fs.existsSync(certFilePath)) {
          return {
            key: fs.readFileSync(keyPath),
            cert: fs.readFileSync(certFilePath)
          };
        }
      } catch (error) {
        console.log(`Zertifikat nicht in ${certDir} gefunden, weiter zum nächsten Ort...`);
      }
    }
    
    return await devCerts.getHttpsServerOptions();
  } else {
    try {
      return {
        key: fs.readFileSync('/etc/letsencrypt/live/digitalepoststelle.jaeger-gruppe.de/privkey.pem'),
        cert: fs.readFileSync('/etc/letsencrypt/live/digitalepoststelle.jaeger-gruppe.de/fullchain.pem'),
        minVersion: 'TLSv1.2'
      };
    } catch (error) {
      console.error('Fehler beim Laden von Zertifikaten in der Produktionsumgebung', error);
      throw error;
    }
  }
}

module.exports = async (env, options) => {
  const dev = options.mode === "development";
  const manifestType = env.manifest || (dev ? 'dev' : 'prod');
  const currentEnv = manifestType === 'dev' ? urls.dev : urls.prod;
  
  const config = {
    devtool: dev ? "source-map" : false,
    entry: {
      polyfill: ["core-js/stable", "regenerator-runtime/runtime"],
      taskpane: ["./src/taskpane/taskpane.js", "./src/taskpane/taskpane.html"],
    },
    output: {
      clean: true,
      path: path.resolve(__dirname, 'dist'),
      filename: '[name].[contenthash].js',
      chunkFilename: '[name].[contenthash].js',
      publicPath: ''
    },
    optimization: {
      moduleIds: 'deterministic',
      runtimeChunk: 'single',
      splitChunks: {
        chunks: 'all',
        maxInitialRequests: Infinity,
        minSize: 20000,
        maxSize: 244000,
        cacheGroups: {
          vendor: {
            test: /[\\/]node_modules[\\/]/,
            name(module) {
              const packageName = module.context.match(
                /[\\/]node_modules[\\/](.*?)([\\/]|$)/
              )[1];
              return `vendor.${packageName.replace('@', '')}`;
            },
            priority: -10,
          },
          default: {
            minChunks: 2,
            priority: -20,
            reuseExistingChunk: true,
          },
        },
      },
    },
    resolve: {
      extensions: [".html", ".js", ".vue"],
      alias: {
        '@': path.resolve(__dirname, 'src'),
      },
    },
    module: {
      rules: [
        {
          test: /\.vue$/,
          loader: 'vue-loader'
        },
        {
          test: /\.js$/,
          exclude: /node_modules/,
          use: {
            loader: "babel-loader",
            options: {
              presets: ["@babel/preset-env"],
              plugins: ['@babel/plugin-syntax-dynamic-import']
            },
          },
        },
        {
          test: /\.html$/,
          exclude: /node_modules/,
          use: "html-loader",
        },
        {
          test: /\.(png|jpg|jpeg|gif|ico|svg)$/,
          type: 'asset/resource',
          generator: {
            filename: 'assets/[name][ext]'
          }
        },
        {
          test: /\.(woff|woff2|eot|ttf|otf)$/i,
          type: 'asset/resource',
        },
        {
          test: /\.css$/,
          use: ['style-loader', 'css-loader']
        },
      ],
    },
    plugins: [
      new VueLoaderPlugin(),
      new HtmlWebpackPlugin({
        filename: "taskpane.html",
        template: "./src/taskpane/taskpane.html",
        inject: true,
        chunks: ["polyfill", "taskpane"],
        publicPath: './',
        favicon: "./assets/cropped-jg-favicon.png",
        minify: !dev && {
          removeComments: true,
          collapseWhitespace: true,
          removeRedundantAttributes: true,
          useShortDoctype: true,
          removeEmptyAttributes: true,
          removeStyleLinkTypeAttributes: true,
          keepClosingSlash: true,
          minifyJS: true,
          minifyCSS: true,
          minifyURLs: true,
        },
      }),
      new CopyWebpackPlugin({
        patterns: [
          {
            from: "assets/*",
            to: "assets/[name][ext][query]",
          },
          {
            from: `manifest.${manifestType}.xml`,
            to: "manifest.xml",
          },
          {
            from: "public/cert-guide.html",
            to: "cert-guide.html",
          },
        ],
      }),
      new webpack.DefinePlugin({
        __VUE_OPTIONS_API__: true,
        __VUE_PROD_DEVTOOLS__: false,
        __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false
      })
    ],
    devServer: {
      headers: {
        "Access-Control-Allow-Origin": "*",
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "SAMEORIGIN",
        "X-XSS-Protection": "1; mode=block",
        "Referrer-Policy": "strict-origin-when-cross-origin"
      },
      static: {
        directory: path.join(__dirname, 'dist'),
        publicPath: '/',
        serveIndex: true,
        watch: true,
      },
      devMiddleware: {
        publicPath: '/',
      },
      server: {
        type: "https",
        options: await getHttpsOptions()
      },
      port: currentEnv.port,
      allowedHosts: ['localhost', 'digitalepoststelle.jaeger-gruppe.de'],
      host: currentEnv.host,
      client: {
        webSocketURL: 'auto://0.0.0.0:0/ws',
      },
      historyApiFallback: {
        rewrites: [
          { from: /./, to: '/taskpane.html' }
        ]
      },
      setupMiddlewares: (middlewares, devServer) => {
        if (!devServer) {
          throw new Error('webpack-dev-server is not defined');
        }

        if (!dev) {
          middlewares.unshift({
            name: 'cert-files',
            middleware: (req, res, next) => {
              if (req.url === '/certs/rootCA.crt') {
                const certPath = path.join(__dirname, 'certs', 'prod', 'rootCA.crt');
                res.setHeader('Content-Type', 'application/x-x509-ca-cert');
                res.setHeader('Content-Disposition', 'attachment; filename=rootCA.crt');
                const fileStream = fs.createReadStream(certPath);
                fileStream.pipe(res);
                return;
              }
              next();
            }
          });

          middlewares.unshift({
            name: 'access-control',
            middleware: (req, res, next) => {
              const isHttps = req.protocol === 'https';
              const isCertPage = req.url === '/cert-guide.html';
              const isCertFile = req.url === '/certs/rootCA.crt';
              const isRoot = req.url === '/' || req.url === '/index.html';

              if (isCertPage || isCertFile) {
                next();
                return;
              }

              const hasCert = fs.existsSync(path.join(__dirname, 'certs', 'prod', 'rootCA.crt'));

              if (isRoot) {
                if (hasCert) {
                  res.writeHead(302, { 
                    Location: 'https://digitalepoststelle.jaeger-gruppe.de/taskpane.html'
                  });
                } else {
                  res.writeHead(302, { 
                    Location: 'http://digitalepoststelle.jaeger-gruppe.de/cert-guide.html'
                  });
                }
                res.end();
                return;
              }

              if (!isHttps && hasCert) {
                res.writeHead(302, { 
                  Location: `https://digitalepoststelle.jaeger-gruppe.de${req.url}`
                });
                res.end();
                return;
              }

              if (!hasCert) {
                res.writeHead(302, { 
                  Location: 'http://digitalepoststelle.jaeger-gruppe.de/cert-guide.html'
                });
                res.end();
                return;
              }

              next();
            }
          });
        }

        return middlewares;
      },
      proxy: [{
        context: ['/process-email/', '/save-document/', '/refresh-cache/'],
        target: dev ? 'https://127.0.0.1:8000' : 'https://digitalepoststelle.jaeger-gruppe.de:8000',
        secure: false,
        changeOrigin: true,
        onError: (err, req, res) => {
          console.log('Proxy Error:', err);
          res.writeHead(500, {
            'Content-Type': 'text/plain',
          });
          res.end('Backend service connection failed, please make sure the backend server is running!');
        }
      }]
    },
    performance: {
      maxEntrypointSize: 1024000,
      maxAssetSize: 1024000,
      hints: dev ? false : 'warning'
    },
  };

  return config;
};
