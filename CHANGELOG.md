## [3.0.0](https://github.com/KRoperUK/sungrow-hass/compare/v2.0.0...v3.0.0) (2026-07-03)


### ⚠ BREAKING CHANGES

* audit remediation for 3.0.0 — classification, dispatch, auth, reliability (#109–#118)
* comprehensive measure-point mapping + classification (#105) (#107)

### Features

* add a reconfigure flow (change region/credentials without delete) ([#87](https://github.com/KRoperUK/sungrow-hass/issues/87)) ([d7b21f0](https://github.com/KRoperUK/sungrow-hass/commit/d7b21f00040b9f9616576cd13e3258db2cde4730)), closes [#80](https://github.com/KRoperUK/sungrow-hass/issues/80)
* add battery power-cap and second forced-charge target controls ([#100](https://github.com/KRoperUK/sungrow-hass/issues/100)) ([31db2cf](https://github.com/KRoperUK/sungrow-hass/commit/31db2cfc14a1fe3cc03c790a0ebc04e3dd0f1d69))
* add French (fr) translation ([#125](https://github.com/KRoperUK/sungrow-hass/issues/125)) ([090c64c](https://github.com/KRoperUK/sungrow-hass/commit/090c64c584287cbd7f2d43cedf28a23c188ca2e4))
* add German (de) translation ([#124](https://github.com/KRoperUK/sungrow-hass/issues/124)) ([93a6c3a](https://github.com/KRoperUK/sungrow-hass/commit/93a6c3a346113f7d0e0248cfa6a985e263b758e9))
* add Spanish (es) translation ([#126](https://github.com/KRoperUK/sungrow-hass/issues/126)) ([54a0589](https://github.com/KRoperUK/sungrow-hass/commit/54a05895502107a7f6b92b127eea8d21db1dfbc1))
* add Welsh (cy) translation ([#123](https://github.com/KRoperUK/sungrow-hass/issues/123)) ([170ea94](https://github.com/KRoperUK/sungrow-hass/commit/170ea9465542b9db48785b0d7d7f21e4d35df6c0))
* comprehensive measure-point mapping + classification ([#105](https://github.com/KRoperUK/sungrow-hass/issues/105)) ([#107](https://github.com/KRoperUK/sungrow-hass/issues/107)) ([70ce6ce](https://github.com/KRoperUK/sungrow-hass/commit/70ce6cebb231b951edf6c53b412517d315d354c6))
* derive dispatch power max from the device model code ([#90](https://github.com/KRoperUK/sungrow-hass/issues/90)) ([d56d260](https://github.com/KRoperUK/sungrow-hass/commit/d56d260fab75749440505419213946a06ab8c3d1)), closes [#81](https://github.com/KRoperUK/sungrow-hass/issues/81)
* document and alias common measuring points from the official docs ([#106](https://github.com/KRoperUK/sungrow-hass/issues/106)) ([ee33dc6](https://github.com/KRoperUK/sungrow-hass/commit/ee33dc60762efa66f66e27db70acdcd3bc550427))
* entity polish for Gold (icon + exception translations) ([#93](https://github.com/KRoperUK/sungrow-hass/issues/93)) ([2b51fc1](https://github.com/KRoperUK/sungrow-hass/commit/2b51fc1a8b7c5ee13b72d0dc3e123a1593ca7fcc))
* harden to Gold — address HA docs audit findings ([#97](https://github.com/KRoperUK/sungrow-hass/issues/97)) ([7a9bc10](https://github.com/KRoperUK/sungrow-hass/commit/7a9bc10740af918f7f89797e88a406bd2dc58795))
* opt-in per-device sensors (EV chargers, meters, extra batteries) ([#84](https://github.com/KRoperUK/sungrow-hass/issues/84)) ([9de8a6e](https://github.com/KRoperUK/sungrow-hass/commit/9de8a6e9204977548ebe667a647578a7ea92d8e2)), closes [#74](https://github.com/KRoperUK/sungrow-hass/issues/74) [#67](https://github.com/KRoperUK/sungrow-hass/issues/67)
* runtime device management for Gold (dynamic + stale devices) ([#95](https://github.com/KRoperUK/sungrow-hass/issues/95)) ([48a521a](https://github.com/KRoperUK/sungrow-hass/commit/48a521a94e42e77033c0efc36833e8711f9ebc74))
* strict typing (Platinum) + ship py.typed ([#96](https://github.com/KRoperUK/sungrow-hass/issues/96)) ([9a40471](https://github.com/KRoperUK/sungrow-hass/commit/9a40471159bd4b31599bdec221145fbf6c036e0f))
* verified dispatch controls + fix kW unit bug ([#101](https://github.com/KRoperUK/sungrow-hass/issues/101)) ([#102](https://github.com/KRoperUK/sungrow-hass/issues/102)) ([7319b98](https://github.com/KRoperUK/sungrow-hass/commit/7319b98217f0f9d0c58e1305cc0c14ab06d42529))


### Bug Fixes

* audit cleanups — sensor coercion, attributes, reauth helper ([#99](https://github.com/KRoperUK/sungrow-hass/issues/99)) ([02d1bc1](https://github.com/KRoperUK/sungrow-hass/commit/02d1bc1aa74e2896ba2f3317ad8180ceb5c12e5a)), closes [#98](https://github.com/KRoperUK/sungrow-hass/issues/98)
* audit remediation for 3.0.0 — classification, dispatch, auth, reliability ([#109](https://github.com/KRoperUK/sungrow-hass/issues/109)–[#118](https://github.com/KRoperUK/sungrow-hass/issues/118)) ([a51aec7](https://github.com/KRoperUK/sungrow-hass/commit/a51aec763271fc7d9df7c8dd31ea1bb8e2199222))
* complete the flow from a late OAuth callback on the manual step ([#86](https://github.com/KRoperUK/sungrow-hass/issues/86)) ([bb16479](https://github.com/KRoperUK/sungrow-hass/commit/bb16479c7b96c42fe6a15877199d6806765413a1)), closes [#75](https://github.com/KRoperUK/sungrow-hass/issues/75)
* correct dispatch parameter encodings per the official API docs ([#103](https://github.com/KRoperUK/sungrow-hass/issues/103)) ([cdb8d53](https://github.com/KRoperUK/sungrow-hass/commit/cdb8d53a6cacff318652baf99b98e19a14104ee2)), closes [#102](https://github.com/KRoperUK/sungrow-hass/issues/102)
* match the typed token-refresh error instead of a bare KeyError ([#91](https://github.com/KRoperUK/sungrow-hass/issues/91)) ([8ea3c48](https://github.com/KRoperUK/sungrow-hass/commit/8ea3c4813321a56c58a69c47cc79814db66e908f)), closes [#82](https://github.com/KRoperUK/sungrow-hass/issues/82) [KRoperUK/pysolarcloud#1](https://github.com/KRoperUK/pysolarcloud/issues/1)
* require pysolarcloud 0.6.0 and drop KeyError refresh fallback ([#92](https://github.com/KRoperUK/sungrow-hass/issues/92)) ([ca83f4b](https://github.com/KRoperUK/sungrow-hass/commit/ca83f4b00ee1d4e7cff792194a1104857a0b5ffc))

## [6.9.0](https://github.com/KRoperUK/sungrow-hass/compare/v6.8.2...v6.9.0) (2026-12-17)


### Features

* **modbus:** read optional grid-meter and load registers on SG-RS/SG-RT ([12de087](https://github.com/KRoperUK/sungrow-hass/commit/12de087c1c067a4bced2cd78e3bbee56ff8fe93d))
* **modbus:** read optional grid-meter and load registers on SG-RS/SG-RT (Refs [#598](https://github.com/KRoperUK/sungrow-hass/issues/598)) ([2cb8c00](https://github.com/KRoperUK/sungrow-hass/commit/2cb8c0017f4920402cb31b4febccdfc43262f719))


### Bug Fixes

* **config-flow:** expose modbus_unit in local Modbus options and setup ([0d683d6](https://github.com/KRoperUK/sungrow-hass/commit/0d683d6bdc97a2bf9c8cd45906c53af83fa3c1bb))
* **config-flow:** expose modbus_unit in local Modbus options and setup (Closes [#591](https://github.com/KRoperUK/sungrow-hass/issues/591)) ([a4eb5b8](https://github.com/KRoperUK/sungrow-hass/commit/a4eb5b864c09c11db8841a55d40d869725d0464c))

## [6.8.2](https://github.com/KRoperUK/sungrow-hass/compare/v6.8.1...v6.8.2) (2026-11-28)


### Bug Fixes

* **cloud_user:** give unit-less device realtime points their catalog unit ([c1dcb1f](https://github.com/KRoperUK/sungrow-hass/commit/c1dcb1f7ec0d99b97f4e0d4a298982c33ff344f5))
* **cloud_user:** give unit-less device realtime points their catalog unit ([e6b574f](https://github.com/KRoperUK/sungrow-hass/commit/e6b574f25a1eccb4b50b6dd6cf85ed6c90ab24f5))

## [6.8.1](https://github.com/KRoperUK/sungrow-hass/compare/v6.8.0...v6.8.1) (2026-11-23)


### Bug Fixes

* **modbus:** renegotiate the SG-D session key on reconnect ([4cde94b](https://github.com/KRoperUK/sungrow-hass/commit/4cde94b841476da769351a3427d7ac3114ec41cb))
* **modbus:** renegotiate the SG-D session key on reconnect ([bc7d003](https://github.com/KRoperUK/sungrow-hass/commit/bc7d003f1c633927b7dd241b5c3309e737329a59)), closes [#574](https://github.com/KRoperUK/sungrow-hass/issues/574)
* **modbus:** split reads wider than the encrypted reply ceiling ([746fe33](https://github.com/KRoperUK/sungrow-hass/commit/746fe33c896e5e0fbb5be6565c6a0d969e1e2ce4))
* **modbus:** split reads wider than the encrypted reply ceiling ([83c7a8b](https://github.com/KRoperUK/sungrow-hass/commit/83c7a8bd4dbeb1c2d9e0e0c8eed9542f777f23f5)), closes [#574](https://github.com/KRoperUK/sungrow-hass/issues/574)

## [6.8.0](https://github.com/KRoperUK/sungrow-hass/compare/v6.7.0...v6.8.0) (2026-11-23)


### Features

* expose reactive response select and regulation-time number ([f2d73ee](https://github.com/KRoperUK/sungrow-hass/commit/f2d73eed54f1e3ce9923698ff025110d3bfb1717)), closes [#559](https://github.com/KRoperUK/sungrow-hass/issues/559)
* hint iHomeManager when meter absent in External EMS mode ([205ace8](https://github.com/KRoperUK/sungrow-hass/commit/205ace87568c2ab613f451363d0db431348bbf02))
* hint iHomeManager when meter absent in External EMS mode ([a90c873](https://github.com/KRoperUK/sungrow-hass/commit/a90c873ee32f4d54e005af54f0bbdc330e9a0b16)), closes [#519](https://github.com/KRoperUK/sungrow-hass/issues/519)
* **modbus:** support SG-D inverters with encrypted Modbus ([#574](https://github.com/KRoperUK/sungrow-hass/issues/574)) ([3f715a2](https://github.com/KRoperUK/sungrow-hass/commit/3f715a29238365d3984a4e06f37e7755986a7459))
* **modbus:** support SG-D inverters with encrypted Modbus ([#574](https://github.com/KRoperUK/sungrow-hass/issues/574)) ([2abdaec](https://github.com/KRoperUK/sungrow-hass/commit/2abdaec90a7c870ad95efbc66421a276a873d92d))


### Bug Fixes

* always fetch fault summary on cloud_user, gate only fault detail ([2973e3b](https://github.com/KRoperUK/sungrow-hass/commit/2973e3ba6d18f122627961d326055f41fac0178e)), closes [#555](https://github.com/KRoperUK/sungrow-hass/issues/555)
* broaden cloud_user except scopes to match OAuth degradation ([4025fb1](https://github.com/KRoperUK/sungrow-hass/commit/4025fb126aee4446a0fafa7cba18c294c9540400)), closes [#556](https://github.com/KRoperUK/sungrow-hass/issues/556)
* build battery_mode select on local Modbus from underlying params ([169a759](https://github.com/KRoperUK/sungrow-hass/commit/169a759e91c1e6345af18c24b57b8e30eb33107a))
* build battery_mode select on local Modbus from underlying params ([7294108](https://github.com/KRoperUK/sungrow-hass/commit/729410800c114beb3a94ecacd207a2c67a03c9c6))
* complete partial embedded point_data from device realtime ([0b0d458](https://github.com/KRoperUK/sungrow-hass/commit/0b0d4584e06adc235d20ed8f64619c72ce50d514)), closes [#558](https://github.com/KRoperUK/sungrow-hass/issues/558)
* **dispatch:** make Stop hold Compulsory mode so it actually stops the battery ([3a3b1c9](https://github.com/KRoperUK/sungrow-hass/commit/3a3b1c93242789ce04fcfdc0d3274877ab6406c1))
* **dispatch:** make Stop hold Compulsory mode so it actually stops the battery ([d8f9d43](https://github.com/KRoperUK/sungrow-hass/commit/d8f9d437d7c38a03ece482ef88841f8d6d557947))
* fail closed on cloud_user has_battery when device fetch fails ([290d586](https://github.com/KRoperUK/sungrow-hass/commit/290d5865fec932da4c06d4385fe0482a8434f728)), closes [#553](https://github.com/KRoperUK/sungrow-hass/issues/553)
* keep per-device sensors whose reading differs from plant ([c2229e5](https://github.com/KRoperUK/sungrow-hass/commit/c2229e50ebfdeb3786d9258880603f1e7c13fa4a)), closes [#554](https://github.com/KRoperUK/sungrow-hass/issues/554)
* mirror Repair/backoff/hint into cloud_user main poll ([34888f5](https://github.com/KRoperUK/sungrow-hass/commit/34888f51ad756682efaaabb4b486c407edfd4a33)), closes [#564](https://github.com/KRoperUK/sungrow-hass/issues/564)
* prune stale devices on cloud_user entries ([bddf0e1](https://github.com/KRoperUK/sungrow-hass/commit/bddf0e1f4e95ec8f2227e174d1757ffa8e74170a)), closes [#560](https://github.com/KRoperUK/sungrow-hass/issues/560)
* recover sibling p-ID units and skip placeholder plant values ([1de933c](https://github.com/KRoperUK/sungrow-hass/commit/1de933c44032b0a23e02cd4acb30c76ee8f92777)), closes [#557](https://github.com/KRoperUK/sungrow-hass/issues/557)
* skip cloud SOC fraction rescale for Modbus battery_level ([aa8a4ed](https://github.com/KRoperUK/sungrow-hass/commit/aa8a4ed64d4f37d5387ce2a1a4f0cb1b591ac5c9))
* skip cloud SOC fraction rescale for Modbus battery_level ([e419d82](https://github.com/KRoperUK/sungrow-hass/commit/e419d824e8816f69ec45de8c8b2ef2904c2ce84f)), closes [#549](https://github.com/KRoperUK/sungrow-hass/issues/549)
* trigger reauth on dead-credential dispatch writes ([ece0e43](https://github.com/KRoperUK/sungrow-hass/commit/ece0e431a7339870090244981b010b08dd57cc73)), closes [#562](https://github.com/KRoperUK/sungrow-hass/issues/562)
* truncate Modbus charge/discharge power to the 10 W device steps ([5ae2243](https://github.com/KRoperUK/sungrow-hass/commit/5ae224379404182cc400614813204056323f2d97))
* truncate Modbus charge/discharge power to the 10 W device steps ([46f16e8](https://github.com/KRoperUK/sungrow-hass/commit/46f16e85582d85b0a0966b1aebb696c3c9133a99))

## [6.7.0](https://github.com/KRoperUK/sungrow-hass/compare/v6.6.0...v6.7.0) (2026-10-26)


### Features

* **api-rate:** count backfill, heartbeat and read-back calls ([f877418](https://github.com/KRoperUK/sungrow-hass/commit/f877418b972b08755db1c49330d1b24ce815e3ef)), closes [#524](https://github.com/KRoperUK/sungrow-hass/issues/524)


### Bug Fixes

* **coordinator:** back off and raise the Repair on side-call rate limits ([6f7f4e7](https://github.com/KRoperUK/sungrow-hass/commit/6f7f4e77157e4b8321d622680408b1755a12f1b8)), closes [#523](https://github.com/KRoperUK/sungrow-hass/issues/523)
* detect grid meter via live power, not just phase voltage ([89f1a87](https://github.com/KRoperUK/sungrow-hass/commit/89f1a87ccfcb8afd795541e652d8892874bbad2c))
* detect grid meter via live power, not just phase voltage ([95b5e24](https://github.com/KRoperUK/sungrow-hass/commit/95b5e24cc0c513c4a7b83282a011f8f81d2b2483))
* **diagnostics:** correct password-at-rest comment and redact the key ([69cf874](https://github.com/KRoperUK/sungrow-hass/commit/69cf87493d6ca3cf7d34ea3d06b1c4fc69b304a1)), closes [#528](https://github.com/KRoperUK/sungrow-hass/issues/528)
* **diagnostics:** strip host:port from recorded Modbus errors ([e50fc78](https://github.com/KRoperUK/sungrow-hass/commit/e50fc7848a2f840ece6959db8effbbb7e70017eb)), closes [#533](https://github.com/KRoperUK/sungrow-hass/issues/533)
* **dispatch:** survive network and malformed-reply errors on writes ([6db4a42](https://github.com/KRoperUK/sungrow-hass/commit/6db4a42bbcd9f91a6274dcddf702b136a83794b3)), closes [#522](https://github.com/KRoperUK/sungrow-hass/issues/522)
* handle entity_id changes in place (HA 2026.11) ([4cb1dfb](https://github.com/KRoperUK/sungrow-hass/commit/4cb1dfb1f6d1cc5c540ab2ebeee31cadc6eb7eaf))
* handle entity_id changes in place (HA 2026.11) ([9a9c3ad](https://github.com/KRoperUK/sungrow-hass/commit/9a9c3ad617a19b98781311c86e559a59039737bc))
* harden dispatch writes, heartbeat stop, catch-up and read-back ([0d711ce](https://github.com/KRoperUK/sungrow-hass/commit/0d711ce95edbf2de0fbc233108760b37bcca0604))
* **heartbeat:** stopping a crashed heartbeat never raises ([47672b6](https://github.com/KRoperUK/sungrow-hass/commit/47672b6d9d342c4eea15430671583df52a90aa9b)), closes [#525](https://github.com/KRoperUK/sungrow-hass/issues/525)
* normalize kW to W for cloud_user per-device power points ([30fe12b](https://github.com/KRoperUK/sungrow-hass/commit/30fe12b3b207e1ab580e41ee99af4e551554176b))
* normalize kW to W for cloud_user per-device power points ([d17bc3c](https://github.com/KRoperUK/sungrow-hass/commit/d17bc3c7117b8915514eb43c7215acc268336eb9)), closes [#536](https://github.com/KRoperUK/sungrow-hass/issues/536)
* rate-limit side calls and count all API spend ([8854671](https://github.com/KRoperUK/sungrow-hass/commit/8854671a762b66b7fc47be4ea4fd87a1609e5c0a))
* redact password, strip host from errors, harden refresh_tokens ([94926fc](https://github.com/KRoperUK/sungrow-hass/commit/94926fc03836604f078caf086eec5e7e6a7194c3))
* **schedule:** retry the restart catch-up until battery controls register ([12225a3](https://github.com/KRoperUK/sungrow-hass/commit/12225a3a30f8f03900426be5c6791e86f952dbca)), closes [#526](https://github.com/KRoperUK/sungrow-hass/issues/526)
* **select:** guard the EMS read-back against overlap and failed polls ([09aa972](https://github.com/KRoperUK/sungrow-hass/commit/09aa972e98533c05fc4000853cff1973f4a7d590)), closes [#531](https://github.com/KRoperUK/sungrow-hass/issues/531)
* **services:** refresh_tokens fails loudly when the token key is missing ([893bf06](https://github.com/KRoperUK/sungrow-hass/commit/893bf06033bd7064f73f62c56ea9dbe174c3c065)), closes [#532](https://github.com/KRoperUK/sungrow-hass/issues/532)


### Performance Improvements

* **coordinator:** persist daily baselines only when they change ([b92a408](https://github.com/KRoperUK/sungrow-hass/commit/b92a40856aa5d771746b3b902ae24199a4967898)), closes [#527](https://github.com/KRoperUK/sungrow-hass/issues/527)

## [6.6.0](https://github.com/KRoperUK/sungrow-hass/compare/v6.5.0...v6.6.0) (2026-10-18)


### Features

* **battery:** expose BMS cell-balancing status (point 58649) ([#504](https://github.com/KRoperUK/sungrow-hass/issues/504)) ([f3f42f1](https://github.com/KRoperUK/sungrow-hass/commit/f3f42f14714cd115cdc8b2f14b0eece1fe39746e)), closes [#501](https://github.com/KRoperUK/sungrow-hass/issues/501)
* **modbus:** add read-only register probe service ([#488](https://github.com/KRoperUK/sungrow-hass/issues/488)) ([13e91f5](https://github.com/KRoperUK/sungrow-hass/commit/13e91f550a0464385c9156ea1ea916a3bf47474e))
* **modbus:** read-only register probe service ([#488](https://github.com/KRoperUK/sungrow-hass/issues/488)) ([d2f5e74](https://github.com/KRoperUK/sungrow-hass/commit/d2f5e7430d680ead13383f21b22707bb052a389f))
* **sensor:** generalise the lifetime-counter dip-hold to grid/battery/PV ([#506](https://github.com/KRoperUK/sungrow-hass/issues/506)) ([e0cc582](https://github.com/KRoperUK/sungrow-hass/commit/e0cc582f6305b2209ce935eff13e1e028eb549fa)), closes [#490](https://github.com/KRoperUK/sungrow-hass/issues/490)


### Bug Fixes

* **cloud_user:** backfill per-device realtime when the device list omits point_data ([df7a258](https://github.com/KRoperUK/sungrow-hass/commit/df7a258721348d066249c107319cbdea28767d2f))
* **cloud_user:** backfill per-device realtime when the device list omits point_data ([e8d5c9a](https://github.com/KRoperUK/sungrow-hass/commit/e8d5c9af44d0bb4c9e9c2c3e687ddd3d36ec457c)), closes [#405](https://github.com/KRoperUK/sungrow-hass/issues/405)
* **cloud:** recognise plant lifetime import total 83105 as cumulative ([#507](https://github.com/KRoperUK/sungrow-hass/issues/507)) ([caa84d9](https://github.com/KRoperUK/sungrow-hass/commit/caa84d93a3b81fff77278f106d0b03efed335e9e))
* **cloud:** recognise plant lifetime import total 83105 as cumulative ([#507](https://github.com/KRoperUK/sungrow-hass/issues/507)) ([ee6cef1](https://github.com/KRoperUK/sungrow-hass/commit/ee6cef161bcf3625230d2e191eaac6721a047107))
* **types:** accommodate HA 2026.10 probatio migration under the dep bump ([33b91d2](https://github.com/KRoperUK/sungrow-hass/commit/33b91d232279cf32f0d170c2c572fbbb90c16db5))

## [6.5.0](https://github.com/KRoperUK/sungrow-hass/compare/v6.4.0...v6.5.0) (2026-10-07)


### Features

* **modbus:** configurable Modbus TCP port for local entries ([#492](https://github.com/KRoperUK/sungrow-hass/issues/492)) ([2a35e41](https://github.com/KRoperUK/sungrow-hass/commit/2a35e413cbdf4237f0b648c36238238406b51bfa)), closes [#485](https://github.com/KRoperUK/sungrow-hass/issues/485)
* **schedule:** sunrise/sunset-relative window boundaries ([#493](https://github.com/KRoperUK/sungrow-hass/issues/493)) ([bd6feda](https://github.com/KRoperUK/sungrow-hass/commit/bd6fedaaef2bafb5285343dcf4772803b1bcf233))


### Bug Fixes

* **modbus:** derive daily battery charge/discharge so the Energy dashboard accepts them ([#491](https://github.com/KRoperUK/sungrow-hass/issues/491)) ([c7f2c85](https://github.com/KRoperUK/sungrow-hass/commit/c7f2c85a619ae879c192d4be886d8f0c06e57a3c)), closes [#486](https://github.com/KRoperUK/sungrow-hass/issues/486)
* **sensor:** hold server-derived load totals through small recompute dips ([#494](https://github.com/KRoperUK/sungrow-hass/issues/494)) ([b833e78](https://github.com/KRoperUK/sungrow-hass/commit/b833e78879b43e34ce2c03f1b82d84a424cbe687)), closes [#487](https://github.com/KRoperUK/sungrow-hass/issues/487)
* set unit_class on backfilled statistics for Home Assistant 2026.11 ([#502](https://github.com/KRoperUK/sungrow-hass/issues/502)) ([a800533](https://github.com/KRoperUK/sungrow-hass/commit/a8005335655c347e086b28af37f029c7fb862f91))

## [6.4.0](https://github.com/KRoperUK/sungrow-hass/compare/v6.3.0...v6.4.0) (2026-09-20)


### Features

* **battery:** derive pack-health spreads from the cell/module extremes ([#480](https://github.com/KRoperUK/sungrow-hass/issues/480)) ([834caa8](https://github.com/KRoperUK/sungrow-hass/commit/834caa84d7822665cfbbb4a9f55d7afc5abe24ed))
* classify cumulative battery/grid energy for the Energy dashboard ([#431](https://github.com/KRoperUK/sungrow-hass/issues/431)) ([#463](https://github.com/KRoperUK/sungrow-hass/issues/463)) ([ade40aa](https://github.com/KRoperUK/sungrow-hass/commit/ade40aa7b658b10c8c88187defa62774759d2d43))
* **modbus:** make the derived daily grid sensors Energy-dashboard sources ([34a64f6](https://github.com/KRoperUK/sungrow-hass/commit/34a64f678c4286cf35bd88ef41c85aafcf3f9911))
* **modbus:** surface the raw daily register beside the derived figure ([da67926](https://github.com/KRoperUK/sungrow-hass/commit/da679265f24a779f3cebf043f5aab394dac34c66))
* **schedule:** let the options form configure more than two windows ([#433](https://github.com/KRoperUK/sungrow-hass/issues/433)) ([#470](https://github.com/KRoperUK/sungrow-hass/issues/470)) ([ad93d95](https://github.com/KRoperUK/sungrow-hass/commit/ad93d955b28f862645ef914d03b0a2cc85ff18df))
* **schedule:** per-window weekday masks, with boundary containment checks ([#481](https://github.com/KRoperUK/sungrow-hass/issues/481)) ([2717ed8](https://github.com/KRoperUK/sungrow-hass/commit/2717ed86b0234f58f4bbc71f20406fde1eba84b1))
* track API call rate and warn before the iSolarCloud quota is exhausted ([#434](https://github.com/KRoperUK/sungrow-hass/issues/434)) ([#465](https://github.com/KRoperUK/sungrow-hass/issues/465)) ([ea02591](https://github.com/KRoperUK/sungrow-hass/commit/ea02591da3df26b8c17efec79156b38c86a2f5ea))


### Bug Fixes

* **deps:** bump sungrow-isolarcloud to 0.18.0 and handle the typed endpoint error ([#469](https://github.com/KRoperUK/sungrow-hass/issues/469)) ([c900875](https://github.com/KRoperUK/sungrow-hass/commit/c90087529b8d010fd05409573268d6c758205110))
* **modbus:** delete the derivation baselines when the entry is removed ([8ed3b52](https://github.com/KRoperUK/sungrow-hass/commit/8ed3b5280e878392802623efc203c8b7400aee00))
* **modbus:** delete the derivation baselines when the entry is removed ([f775bef](https://github.com/KRoperUK/sungrow-hass/commit/f775befa9bbffeb44f09eb3609c5336dec17a88d))
* **modbus:** derive daily grid import/export from the lifetime counters ([141ff51](https://github.com/KRoperUK/sungrow-hass/commit/141ff5152639ac044773232323c984d21883b89d)), closes [#471](https://github.com/KRoperUK/sungrow-hass/issues/471)
* **modbus:** give the u32 energy totals a 32-bit NAN sentinel ([#401](https://github.com/KRoperUK/sungrow-hass/issues/401)) ([#468](https://github.com/KRoperUK/sungrow-hass/issues/468)) ([8c1c86f](https://github.com/KRoperUK/sungrow-hass/commit/8c1c86fbe1271ba61fefa73fa0187f396e5aff91))
* **modbus:** hold a glitched grid counter instead of spiking the dashboard ([#475](https://github.com/KRoperUK/sungrow-hass/issues/475)) ([e322424](https://github.com/KRoperUK/sungrow-hass/commit/e322424e77d10aef40c42c48ed3bb714d4fb561d))
* **number:** make the kW charge/discharge slider usable and guard the open dispatch ceiling ([#450](https://github.com/KRoperUK/sungrow-hass/issues/450)) ([#461](https://github.com/KRoperUK/sungrow-hass/issues/461)) ([f293fc0](https://github.com/KRoperUK/sungrow-hass/commit/f293fc04c0393844140cf3487999794892129587))
* **oauth:** accept pasted `code=...` fragments and map the real token-exchange error ([#396](https://github.com/KRoperUK/sungrow-hass/issues/396)) ([#466](https://github.com/KRoperUK/sungrow-hass/issues/466)) ([e7f3d95](https://github.com/KRoperUK/sungrow-hass/commit/e7f3d952b80227f0f61b2ffaa31b543efa9a3720))

## [6.3.0](https://github.com/KRoperUK/sungrow-hass/compare/v6.2.0...v6.3.0) (2026-09-15)


### Features

* bump sungrow-isolarcloud to 0.16.0 ([4992b53](https://github.com/KRoperUK/sungrow-hass/commit/4992b5325451d76e19f011e16d2cd1f4fd617de5))
* drive plant Fault sensor from getDevFaultCountByPsId ([#457](https://github.com/KRoperUK/sungrow-hass/issues/457)) ([00822ce](https://github.com/KRoperUK/sungrow-hass/commit/00822cece887ef5c067d5396b50d9ee35f494e22))
* plant fault binary sensor and EV charger sensors ([#456](https://github.com/KRoperUK/sungrow-hass/issues/456), [#457](https://github.com/KRoperUK/sungrow-hass/issues/457)) ([f37a212](https://github.com/KRoperUK/sungrow-hass/commit/f37a212bc47f6e34f537d3734ba050b451376e61))
* size battery dispatch ceiling from real capacity ([#450](https://github.com/KRoperUK/sungrow-hass/issues/450)) ([ad1d69f](https://github.com/KRoperUK/sungrow-hass/commit/ad1d69febde14519c11f1f6d8e8f33bda4e88660))


### Bug Fixes

* attach unit/device-class to cloud_user Current Power ([#384](https://github.com/KRoperUK/sungrow-hass/issues/384)) ([32f4c82](https://github.com/KRoperUK/sungrow-hass/commit/32f4c82de28ae844979083b822765236a7213653))
* **ci:** match the release-please commit by subject, not anywhere in the body ([#454](https://github.com/KRoperUK/sungrow-hass/issues/454)) ([6af67ea](https://github.com/KRoperUK/sungrow-hass/commit/6af67eab6e5832b89f7aa12c30e1bdb5b8f23f06))

## [6.2.0](https://github.com/KRoperUK/sungrow-hass/compare/v6.1.0...v6.2.0) (2026-09-15)


### Features

* **blueprints:** ship dispatch automation blueprints ([#452](https://github.com/KRoperUK/sungrow-hass/issues/452)) ([dfa451c](https://github.com/KRoperUK/sungrow-hass/commit/dfa451c6525c2565c8529fd1114ea210938ab9a2)), closes [#432](https://github.com/KRoperUK/sungrow-hass/issues/432)
* **diagnostics:** decode the lifetime total_yield under every candidate scale ([#435](https://github.com/KRoperUK/sungrow-hass/issues/435)) ([#443](https://github.com/KRoperUK/sungrow-hass/issues/443)) ([f2fc9ac](https://github.com/KRoperUK/sungrow-hass/commit/f2fc9ac9413a00d326e41c24fa57d8d661d12677))
* **repairs:** report a dispatch slider capped by an unknown nameplate ([#429](https://github.com/KRoperUK/sungrow-hass/issues/429)) ([#446](https://github.com/KRoperUK/sungrow-hass/issues/446)) ([c12a8d2](https://github.com/KRoperUK/sungrow-hass/commit/c12a8d2c7267e67b1443e4e7c2a41798608ca67a))


### Bug Fixes

* **ci:** tolerate an already-deleted tag ref in release cleanup ([#449](https://github.com/KRoperUK/sungrow-hass/issues/449)) ([e1089cf](https://github.com/KRoperUK/sungrow-hass/commit/e1089cf4f66be7513e1dfcc6c9bcd0cbcd52e46a)), closes [#444](https://github.com/KRoperUK/sungrow-hass/issues/444)
* **cloud_user:** keep per-device sensors alive when the refresh fails ([#439](https://github.com/KRoperUK/sungrow-hass/issues/439)) ([#440](https://github.com/KRoperUK/sungrow-hass/issues/440)) ([4b10a87](https://github.com/KRoperUK/sungrow-hass/commit/4b10a8781970d549c20f389d8b1dcc31c5550fb6))
* **number:** allow dispatch writes up to the resolved inverter rating ([#451](https://github.com/KRoperUK/sungrow-hass/issues/451)) ([78ca1c0](https://github.com/KRoperUK/sungrow-hass/commit/78ca1c059fb0ce7da0bf1a3600e7775e4682d2fa))
* **number:** clamp a restored value to the current slider bounds ([#425](https://github.com/KRoperUK/sungrow-hass/issues/425)) ([#441](https://github.com/KRoperUK/sungrow-hass/issues/441)) ([194a8f8](https://github.com/KRoperUK/sungrow-hass/commit/194a8f812b6d248e2bb69e7d0e75fda6e1b395e4))

## [6.1.0](https://github.com/KRoperUK/sungrow-hass/compare/v6.0.0...v6.1.0) (2026-09-12)


### Features

* add India (isolarcloud.in) gateway region ([#406](https://github.com/KRoperUK/sungrow-hass/issues/406)) ([3675f79](https://github.com/KRoperUK/sungrow-hass/commit/3675f79ef7181becc999af2844bc886518bf5d6d))
* **cloud_user:** surface per-device points such as battery SOC ([#389](https://github.com/KRoperUK/sungrow-hass/issues/389)) ([#393](https://github.com/KRoperUK/sungrow-hass/issues/393)) ([e8a78ea](https://github.com/KRoperUK/sungrow-hass/commit/e8a78ea9b9ada8abef343170e7cb53c8150e266c))


### Bug Fixes

* **backfill:** keep hourly statistics intact across overlapping runs ([#420](https://github.com/KRoperUK/sungrow-hass/issues/420)) ([06c21bd](https://github.com/KRoperUK/sungrow-hass/commit/06c21bdeab104b2a75307bcf2f80e64c37162aa4))
* **config_flow:** repair cloud_user reconfigure and stop reauth losing settings ([#419](https://github.com/KRoperUK/sungrow-hass/issues/419)) ([5472cfd](https://github.com/KRoperUK/sungrow-hass/commit/5472cfdaae57dddebc6dd56f13dc41333310c20f))
* **deps:** bump sungrow-isolarcloud to 0.15.1 for India authorization ([#418](https://github.com/KRoperUK/sungrow-hass/issues/418)) ([521f8b5](https://github.com/KRoperUK/sungrow-hass/commit/521f8b5ba85b0bd8ba73c0a98ed17efe065077d4))
* **device:** nest devices with via_device_id instead of deprecated via_device ([#413](https://github.com/KRoperUK/sungrow-hass/issues/413)) ([aa50b4f](https://github.com/KRoperUK/sungrow-hass/commit/aa50b4f77400be03ebb5f32d0aa093ee33e433e3))
* **device:** stop inventing a via_device parent on local Modbus entries ([#383](https://github.com/KRoperUK/sungrow-hass/issues/383)) ([#392](https://github.com/KRoperUK/sungrow-hass/issues/392)) ([127ac6f](https://github.com/KRoperUK/sungrow-hass/commit/127ac6fc92b039cedb9b70b46cffc1aad51ae3ef))
* **dispatch:** harden forced-dispatch safety and battery SOC scaling ([#410](https://github.com/KRoperUK/sungrow-hass/issues/410)) ([3a68cd0](https://github.com/KRoperUK/sungrow-hass/commit/3a68cd04a1dd6e1160181bca8f798ec6a1ef8748))
* **local-modbus:** never let WiNet-S discovery overwrite a chosen host ([#414](https://github.com/KRoperUK/sungrow-hass/issues/414)) ([cb07d06](https://github.com/KRoperUK/sungrow-hass/commit/cb07d06428109696c0cdf5c013998e1604e6e146))
* **modbus:** don't publish zeros for an absent grid meter ([#387](https://github.com/KRoperUK/sungrow-hass/issues/387)) ([#394](https://github.com/KRoperUK/sungrow-hass/issues/394)) ([ca2b375](https://github.com/KRoperUK/sungrow-hass/commit/ca2b375d344f06a2a5d4f4a9c68a5a8c016e011b))
* **modbus:** gate MPPT points by model ([#399](https://github.com/KRoperUK/sungrow-hass/issues/399)) ([6d110dd](https://github.com/KRoperUK/sungrow-hass/commit/6d110dd3104e9d7af6f020889461fef106d5ea8f))
* **modbus:** restore daily_yield/total_yield on SH hybrids ([#382](https://github.com/KRoperUK/sungrow-hass/issues/382)) ([#390](https://github.com/KRoperUK/sungrow-hass/issues/390)) ([87f4261](https://github.com/KRoperUK/sungrow-hass/commit/87f4261ab971d1f5842eb8a0a58850ee84732564))
* **modbus:** stop derived daily_yield reporting the lifetime total ([#416](https://github.com/KRoperUK/sungrow-hass/issues/416)) ([0ceb59d](https://github.com/KRoperUK/sungrow-hass/commit/0ceb59d8c30c76a14782721a3383fd4d21738a54))
* **number:** publish state when a dispatch value is written ([#424](https://github.com/KRoperUK/sungrow-hass/issues/424)) ([5b0453f](https://github.com/KRoperUK/sungrow-hass/commit/5b0453f86134fad44fe0d1c3ed58085848871e00))
* **number:** size dispatch sliders from the plant's inverter rating ([#422](https://github.com/KRoperUK/sungrow-hass/issues/422)) ([#423](https://github.com/KRoperUK/sungrow-hass/issues/423)) ([8a02a5d](https://github.com/KRoperUK/sungrow-hass/commit/8a02a5d421381b3f466132555bf9a89e765faa01))
* **sensor:** keep a state class on named cloud_user points without a unit ([#384](https://github.com/KRoperUK/sungrow-hass/issues/384)) ([#391](https://github.com/KRoperUK/sungrow-hass/issues/391)) ([198121e](https://github.com/KRoperUK/sungrow-hass/commit/198121e900f25590294871f3774936254c7e86bc))
* **setup:** register services on every transport and isolate per-plant probes ([#411](https://github.com/KRoperUK/sungrow-hass/issues/411)) ([530456f](https://github.com/KRoperUK/sungrow-hass/commit/530456f64c01b7761af995d2ed468f5754a376d4))

## [6.0.0](https://github.com/KRoperUK/sungrow-hass/compare/v5.6.1...v6.0.0) (2026-07-22)


### ⚠ BREAKING CHANGES

* sensor.*_running_state_raw and sensor.*_device_type_code now emit human-readable enum labels ("Running", "Emergency Stop", "SG3.6RS", …) instead of the raw integer state codes they used to hold ([#325](https://github.com/KRoperUK/sungrow-hass/issues/325)). Automations that compared to a numeric-looking string on those entities need to be updated to the enum label — HA does not warn about the mismatch, they just silently stop firing.
* sensor.*_battery_soc on SBH cloud plants now reports a proper 0-100 percentage instead of the previous 0.00-1.00 fraction ([#228](https://github.com/KRoperUK/sungrow-hass/issues/228)). Remove any manual `* 100` from templates, automations or Lovelace cards built against the old values. Long-term statistics for these entities are not rewritten on upgrade — use the sungrow.backfill service if you want a clean history for the affected period.

### Features

* **config_flow:** clarify transport-mode selector labels ([#377](https://github.com/KRoperUK/sungrow-hass/issues/377)) ([a948b59](https://github.com/KRoperUK/sungrow-hass/commit/a948b594dd8459bd17ae943242f5dc84aed4b5f7))
* **config_flow:** guided Modbus setup wizard ([#374](https://github.com/KRoperUK/sungrow-hass/issues/374)) ([#378](https://github.com/KRoperUK/sungrow-hass/issues/378)) ([4b1b4b5](https://github.com/KRoperUK/sungrow-hass/commit/4b1b4b57b88bc66d3674bbbb442d5eec11ab1640))
* **config_flow:** plant selection picker for multi-plant accounts ([#358](https://github.com/KRoperUK/sungrow-hass/issues/358)) ([#372](https://github.com/KRoperUK/sungrow-hass/issues/372)) ([eb75109](https://github.com/KRoperUK/sungrow-hass/commit/eb75109bb3b609f5dab1c88a1c8fbd16bb397889))
* **diagnostics:** include active Repair issues in the diagnostics bundle ([#365](https://github.com/KRoperUK/sungrow-hass/issues/365)) ([918d458](https://github.com/KRoperUK/sungrow-hass/commit/918d458bd6c5efafbc3f93a33072305a30606a9e))
* **dispatch:** scheduled forced-charge / forced-discharge windows ([#359](https://github.com/KRoperUK/sungrow-hass/issues/359)) ([#373](https://github.com/KRoperUK/sungrow-hass/issues/373)) ([6b8af7f](https://github.com/KRoperUK/sungrow-hass/commit/6b8af7f2f4d6cdd8cb5919ea6bf05fa0b77cb27b))
* **modbus:** add string data_type for firmware/serial identity registers ([#329](https://github.com/KRoperUK/sungrow-hass/issues/329)) ([5368674](https://github.com/KRoperUK/sungrow-hass/commit/5368674b2fd3289c257dd5ed989ec18a269192ff))
* **modbus:** ARM + DSP software version strings ([#344](https://github.com/KRoperUK/sungrow-hass/issues/344)) ([abf7a91](https://github.com/KRoperUK/sungrow-hass/commit/abf7a9148ca1c1310924983524d127c424a0bd11))
* **modbus:** decode power_flow_status bits into per-flow binary sensors ([#328](https://github.com/KRoperUK/sungrow-hass/issues/328)) ([451790e](https://github.com/KRoperUK/sungrow-hass/commit/451790ed226f0ae3c3182d665223cde6bbf856ff))
* **modbus:** decode running_state_raw and device_type_code as enum sensors ([#325](https://github.com/KRoperUK/sungrow-hass/issues/325)) ([2f76d2d](https://github.com/KRoperUK/sungrow-hass/commit/2f76d2d9790c3e3d3e8db4dc189c28dfe27e5ef2))
* **modbus:** expand device_type_code coverage to full SG-RS/SG-RT/MG lineup ([#337](https://github.com/KRoperUK/sungrow-hass/issues/337)) ([889819b](https://github.com/KRoperUK/sungrow-hass/commit/889819b38a8a376d4a4458c4b65f869284f10507))
* **modbus:** per-model datasheet catalog sizes battery power slider ([#339](https://github.com/KRoperUK/sungrow-hass/issues/339)) ([150ddb3](https://github.com/KRoperUK/sungrow-hass/commit/150ddb3b729b15fbee3750090a0fbfdbda5953e1))
* **modbus:** SH hybrid local holding-register control ([#338](https://github.com/KRoperUK/sungrow-hass/issues/338)) ([57a8ff6](https://github.com/KRoperUK/sungrow-hass/commit/57a8ff628fc4470fcde9002fc3de3e0ca5607237))
* **modbus:** Sungrow protocol version diagnostic sensor ([#345](https://github.com/KRoperUK/sungrow-hass/issues/345)) ([d3ad584](https://github.com/KRoperUK/sungrow-hass/commit/d3ad58412e9291ceebadffa6fbf1b845cfe394de))
* **sensor:** expose modbus_diagnostics as a diagnostic entity ([#367](https://github.com/KRoperUK/sungrow-hass/issues/367)) ([a185df4](https://github.com/KRoperUK/sungrow-hass/commit/a185df4d27aed1afacff18482f259b67b2533826))
* **services:** sungrow.refresh_tokens for support triage ([#368](https://github.com/KRoperUK/sungrow-hass/issues/368)) ([ffc04e1](https://github.com/KRoperUK/sungrow-hass/commit/ffc04e117bdc7537277ab68695087635fffe5ec6))


### Bug Fixes

* **backfill:** specify mean_type for HA 2026.11 compatibility ([09c68e7](https://github.com/KRoperUK/sungrow-hass/commit/09c68e7335db56a37d116feee2ded501a28f4eb5))
* clean up SBH SOC scaling and legacy charge_discharge select ([#314](https://github.com/KRoperUK/sungrow-hass/issues/314)) ([ded469e](https://github.com/KRoperUK/sungrow-hass/commit/ded469e62efe9ed35fb0d655c752722a441e600b))
* **config_flow:** catch OAuth invalid_grant gracefully ([8b97774](https://github.com/KRoperUK/sungrow-hass/commit/8b9777473b5215b445b61b4f1666463da84daa97))
* **config_flow:** normalize and validate the OAuth redirect URI ([#342](https://github.com/KRoperUK/sungrow-hass/issues/342)) ([46c1299](https://github.com/KRoperUK/sungrow-hass/commit/46c1299a38c3dffa6b4d730f3afb78b34d7b9da2))
* **config_flow:** retire the cloud+modbus transport ([#348](https://github.com/KRoperUK/sungrow-hass/issues/348)) ([#364](https://github.com/KRoperUK/sungrow-hass/issues/364)) ([54f5592](https://github.com/KRoperUK/sungrow-hass/commit/54f55925db4ceec1c833ec7c719bb4c792bb3b32))
* **dispatch:** skip cross-entry unique_id collisions cleanly ([114c92a](https://github.com/KRoperUK/sungrow-hass/commit/114c92a7cf668322057e12acb7548974c0aba0b1))
* **migration:** sweep stale charge_discharge_command select rows ([#314](https://github.com/KRoperUK/sungrow-hass/issues/314)) ([05971b3](https://github.com/KRoperUK/sungrow-hass/commit/05971b34e4724fddc96f5ec710ae67d0b5c62dbd))
* rc10 follow-ups (backfill mean_type, invalid_grant, cross-entry dedup) ([f4028a5](https://github.com/KRoperUK/sungrow-hass/commit/f4028a5dbb1b00b327eb2fdb7820dc181d649ce1))
* **sensor:** scale 0-1 battery SOC to percentage for cloud SBH plants ([#314](https://github.com/KRoperUK/sungrow-hass/issues/314)) ([da48eb8](https://github.com/KRoperUK/sungrow-hass/commit/da48eb851b505555688ab350b689aa82b98c4252))
* **tests:** stop leaking coroutines in reachability property test ([#376](https://github.com/KRoperUK/sungrow-hass/issues/376)) ([d2a86a5](https://github.com/KRoperUK/sungrow-hass/commit/d2a86a520e82b68eb2d350790c715aaeda840b34)), closes [#375](https://github.com/KRoperUK/sungrow-hass/issues/375)


### Documentation

* v6 upgrading notes for enum-sensor and SBH SOC changes ([#379](https://github.com/KRoperUK/sungrow-hass/issues/379)) ([1e07965](https://github.com/KRoperUK/sungrow-hass/commit/1e07965a32702d1d5d6a90f6ab931ed6a57b814f))

## [5.6.1](https://github.com/KRoperUK/sungrow-hass/compare/v5.6.0...v5.6.1) (2026-07-18)


### Bug Fixes

* **modbus:** cap read blocks at Modbus 125-register protocol limit ([#319](https://github.com/KRoperUK/sungrow-hass/issues/319)) ([49ed605](https://github.com/KRoperUK/sungrow-hass/commit/49ed605c3f0b04a6b341c26315197b630ac6cced))

## [5.6.0](https://github.com/KRoperUK/sungrow-hass/compare/v5.5.0...v5.6.0) (2026-07-18)


### Features

* **modbus:** local active-power control via ModbusControl ([#220](https://github.com/KRoperUK/sungrow-hass/issues/220)) ([#315](https://github.com/KRoperUK/sungrow-hass/issues/315)) ([a0e800b](https://github.com/KRoperUK/sungrow-hass/commit/a0e800b428f5867fd447afcc79155dd088a7ca49))


### Bug Fixes

* **modbus:** omit phantom via_device when no cloud plant ([#316](https://github.com/KRoperUK/sungrow-hass/issues/316)) ([9eba9d2](https://github.com/KRoperUK/sungrow-hass/commit/9eba9d274413ff8982febfe808bba28358ef70ef))
* **modbus:** recreate client and free WiNet-S socket so reloads heal ([#312](https://github.com/KRoperUK/sungrow-hass/issues/312)) ([10441e6](https://github.com/KRoperUK/sungrow-hass/commit/10441e65a97168dc5197effc9c1f38ffe9650d44))

## [5.5.0](https://github.com/KRoperUK/sungrow-hass/compare/v5.4.0...v5.5.0) (2026-07-18)


### Features

* **modbus:** seed register map from model string; expand SG MPPT3 ([#219](https://github.com/KRoperUK/sungrow-hass/issues/219)) ([#310](https://github.com/KRoperUK/sungrow-hass/issues/310)) ([19cae73](https://github.com/KRoperUK/sungrow-hass/commit/19cae739734aff15034f3d6f8079419f7981ec5f))

## [5.4.0](https://github.com/KRoperUK/sungrow-hass/compare/v5.3.0...v5.4.0) (2026-07-18)


### Features

* **modbus:** expand family auto-detect for SH hybrids and SG three-phase ([#219](https://github.com/KRoperUK/sungrow-hass/issues/219)) ([#308](https://github.com/KRoperUK/sungrow-hass/issues/308)) ([68ee9cd](https://github.com/KRoperUK/sungrow-hass/commit/68ee9cddc8cd5701f336dc4ae88cc227eb96318d))

## [5.3.0](https://github.com/KRoperUK/sungrow-hass/compare/v5.2.0...v5.3.0) (2026-07-18)


### Features

* enable cloud_user dispatch via UserControl ([#271](https://github.com/KRoperUK/sungrow-hass/issues/271)) ([#306](https://github.com/KRoperUK/sungrow-hass/issues/306)) ([d11b4d8](https://github.com/KRoperUK/sungrow-hass/commit/d11b4d813d81553f6369dfea1a39f26bb97260ed))

## [5.2.0](https://github.com/KRoperUK/sungrow-hass/compare/v5.1.0...v5.2.0) (2026-07-18)


### Features

* periodic EMS dispatch state read-back ([#286](https://github.com/KRoperUK/sungrow-hass/issues/286)) ([#298](https://github.com/KRoperUK/sungrow-hass/issues/298)) ([156f6c1](https://github.com/KRoperUK/sungrow-hass/commit/156f6c1bd71ef56956ee70db33054af11fc07b20))
* select tests, cloud_user sensors, device_helpers refactor ([#297](https://github.com/KRoperUK/sungrow-hass/issues/297)) ([cae3a59](https://github.com/KRoperUK/sungrow-hass/commit/cae3a59b6538b8653aabb357407873fe42dedac9))

## [5.1.0](https://github.com/KRoperUK/sungrow-hass/compare/v5.0.0...v5.1.0) (2026-07-17)


### Features

* cache unsupported device types, add services.py tests ([#295](https://github.com/KRoperUK/sungrow-hass/issues/295)) ([3f189fa](https://github.com/KRoperUK/sungrow-hass/commit/3f189fac5a320a4dfc324fd5641ed0c926180c0a))

## [5.0.0](https://github.com/KRoperUK/sungrow-hass/compare/v4.1.0...v5.0.0) (2026-07-17)


### ⚠ BREAKING CHANGES

* select.*_charge_discharge_command is replaced by select.*_battery_mode with renamed options. Update automations or use sungrow.set_battery_mode.
* **dispatch:** select.*_charge_discharge_command is replaced by select.*_battery_mode with renamed options. Update automations or use sungrow.set_battery_mode.

### Features

* cloud_user realtime — map getPsDetail to measure points ([#269](https://github.com/KRoperUK/sungrow-hass/issues/269)) ([#276](https://github.com/KRoperUK/sungrow-hass/issues/276)) ([10a46e3](https://github.com/KRoperUK/sungrow-hass/commit/10a46e3bf6e7e2789e001e974b5e7f554590ad82))
* cloud_user transport (email/password) + config flow ([#268](https://github.com/KRoperUK/sungrow-hass/issues/268)) ([#275](https://github.com/KRoperUK/sungrow-hass/issues/275)) ([96d94f8](https://github.com/KRoperUK/sungrow-hass/commit/96d94f8d72292be08016941a83d027e3dddb73bc))
* **dispatch:** unified Battery Mode select + set_battery_mode service ([#284](https://github.com/KRoperUK/sungrow-hass/issues/284)) ([e5bd744](https://github.com/KRoperUK/sungrow-hass/commit/e5bd744ff3adb7c040709d1b59f35b8591ebf3c9))
* per-model measure-point capability map ([#251](https://github.com/KRoperUK/sungrow-hass/issues/251)) ([#259](https://github.com/KRoperUK/sungrow-hass/issues/259)) ([1f831cc](https://github.com/KRoperUK/sungrow-hass/commit/1f831ccd314e7717ce833cb9c402be023eeb42bc))
* point-discovery catalog in diagnostics ([#252](https://github.com/KRoperUK/sungrow-hass/issues/252)) ([#261](https://github.com/KRoperUK/sungrow-hass/issues/261)) ([61caa6f](https://github.com/KRoperUK/sungrow-hass/commit/61caa6fa7253defd28943ee510cfff47de99c7e7))
* surface silent EMS heartbeat death as a Repair ([#254](https://github.com/KRoperUK/sungrow-hass/issues/254)) ([#266](https://github.com/KRoperUK/sungrow-hass/issues/266)) ([763dc5d](https://github.com/KRoperUK/sungrow-hass/commit/763dc5dd937c65124a1aef1003ab0fa227651e68))
* verify dispatch actuation, retry, then Repair if unapplied ([#254](https://github.com/KRoperUK/sungrow-hass/issues/254)) ([#273](https://github.com/KRoperUK/sungrow-hass/issues/273)) ([9e42709](https://github.com/KRoperUK/sungrow-hass/commit/9e42709ed1461c73dd5a86f74f5c9111b8b85ee1))


### Bug Fixes

* **cloud_user:** catalog plant point 83123 as total feed-in ([#282](https://github.com/KRoperUK/sungrow-hass/issues/282)) ([efd2d74](https://github.com/KRoperUK/sungrow-hass/commit/efd2d74e952f56dab54626a6075c44d74fe51458)), closes [#281](https://github.com/KRoperUK/sungrow-hass/issues/281)
* **cloud_user:** resolve realtime point names via the catalog ([#269](https://github.com/KRoperUK/sungrow-hass/issues/269)) ([#278](https://github.com/KRoperUK/sungrow-hass/issues/278)) ([433c946](https://github.com/KRoperUK/sungrow-hass/commit/433c946dd3bf8481e97328a22b3f3bda87a7c569))
* **dispatch:** default Forced Dispatch Duration to 60 minutes ([#283](https://github.com/KRoperUK/sungrow-hass/issues/283)) ([8b1df3b](https://github.com/KRoperUK/sungrow-hass/commit/8b1df3b3ff7bbb1d34c3fd8fcf4becc6f1ddd559))
* normalize kW→W for cloud_user power sensors ([#285](https://github.com/KRoperUK/sungrow-hass/issues/285)) ([6c0d3fa](https://github.com/KRoperUK/sungrow-hass/commit/6c0d3fa18e67aaac53413f1c6c9d3984ba6e1dd0))

## [4.1.0](https://github.com/KRoperUK/sungrow-hass/compare/v4.0.2...v4.1.0) (2026-07-15)


### Features

* auto-request battery charge/discharge power for ESS devices ([#249](https://github.com/KRoperUK/sungrow-hass/issues/249)) ([83fd09b](https://github.com/KRoperUK/sungrow-hass/commit/83fd09b50e762ec4a30852ad3bb1c0899797547d))

## [4.0.2](https://github.com/KRoperUK/sungrow-hass/compare/v4.0.1...v4.0.2) (2026-07-14)


### Bug Fixes

* **config-flow:** back-fill app_id at setup time, not only migration ([#245](https://github.com/KRoperUK/sungrow-hass/issues/245)) ([#248](https://github.com/KRoperUK/sungrow-hass/issues/248)) ([474a954](https://github.com/KRoperUK/sungrow-hass/commit/474a954838cd74b8e4b246817d6bb66c33a5007f))
* **config-flow:** handle missing app_id in reconfigure/reauth ([#245](https://github.com/KRoperUK/sungrow-hass/issues/245)) ([#246](https://github.com/KRoperUK/sungrow-hass/issues/246)) ([5ec1318](https://github.com/KRoperUK/sungrow-hass/commit/5ec13184b266a71cca1fecdc96668b7fb73ca693))

## [4.0.1](https://github.com/KRoperUK/sungrow-hass/compare/v4.0.0...v4.0.1) (2026-07-13)


### Bug Fixes

* **ci:** upload HACS zip asset to releases ([#243](https://github.com/KRoperUK/sungrow-hass/issues/243)) ([420e070](https://github.com/KRoperUK/sungrow-hass/commit/420e0702357a49514a0344cd9146923b7264039b))

## [4.0.0](https://github.com/KRoperUK/sungrow-hass/compare/v3.4.1...v4.0.0) (2026-07-13)


### ⚠ BREAKING CHANGES

* Config entry VERSION bumped from 2 to 3; existing cloud entries are migrated to include an explicit transport field. The config flow now presents a transport-mode choice as the first step.
* Cloud and local Modbus connections are now configured as separate integration entries. Existing local-mode config entries must be re-added after upgrading. Cloud-only users are unaffected.

### Features

* add Modbus local polling support ([c2b35f9](https://github.com/KRoperUK/sungrow-hass/commit/c2b35f90d69bae66c602f1f1a77532708795bd81))
* discovery offers to add local Modbus to an existing cloud entry ([#218](https://github.com/KRoperUK/sungrow-hass/issues/218)) ([c3c99d8](https://github.com/KRoperUK/sungrow-hass/commit/c3c99d8690864a90f7596d8a34110baa002c92d3))
* discovery offers to add local Modbus to an existing cloud entry ([#218](https://github.com/KRoperUK/sungrow-hass/issues/218)) ([c3c99d8](https://github.com/KRoperUK/sungrow-hass/commit/c3c99d8690864a90f7596d8a34110baa002c92d3))
* discovery offers to add local Modbus to an existing cloud entry ([#218](https://github.com/KRoperUK/sungrow-hass/issues/218)) ([709d315](https://github.com/KRoperUK/sungrow-hass/commit/709d3159b5586a5078e6cea190572c8d817a4358))
* extend local Modbus support with SH-RT hybrid maps and family auto-detection ([5873f52](https://github.com/KRoperUK/sungrow-hass/commit/5873f52a4ec9b1d8dbc2f94fee20c84b1735c8fe))
* hybrid local+cloud polish for pre-release testing ([d77e429](https://github.com/KRoperUK/sungrow-hass/commit/d77e429bca831c78c87d5e05df9518d234c00522))
* local Modbus client + SG-RS register map ([#159](https://github.com/KRoperUK/sungrow-hass/issues/159) phase 1) ([#213](https://github.com/KRoperUK/sungrow-hass/issues/213)) ([c37cb28](https://github.com/KRoperUK/sungrow-hass/commit/c37cb2824d595f8f9ede7aa8c26f19ad227c4bf2))
* Modbus connectivity sensor, diagnostics, and re-nest improvements ([a2efd0e](https://github.com/KRoperUK/sungrow-hass/commit/a2efd0e38831ae0874574e30783cf36b5abe256b))
* Modbus connectivity sensor, diagnostics, and re-nest improvements ([93063eb](https://github.com/KRoperUK/sungrow-hass/commit/93063ebd773304c86e85a71ff667d4327e4a0823))
* **modbus:** surface a daily_yield diagnostic dump on the sensor ([#223](https://github.com/KRoperUK/sungrow-hass/issues/223)) ([a7c2fb0](https://github.com/KRoperUK/sungrow-hass/commit/a7c2fb0d543605a4daab33056dbe61f6c7d122f0))
* **modbus:** surface a daily_yield diagnostic dump on the sensor ([#223](https://github.com/KRoperUK/sungrow-hass/issues/223)) ([a7c2fb0](https://github.com/KRoperUK/sungrow-hass/commit/a7c2fb0d543605a4daab33056dbe61f6c7d122f0))
* **modbus:** surface a daily_yield diagnostic dump on the sensor ([#223](https://github.com/KRoperUK/sungrow-hass/issues/223)) ([e3b9855](https://github.com/KRoperUK/sungrow-hass/commit/e3b9855de5edf0fe5fa54625358c78e14d73235a))
* opt-in local Modbus transport with cloud merge ([#159](https://github.com/KRoperUK/sungrow-hass/issues/159) phase 2) ([22140f9](https://github.com/KRoperUK/sungrow-hass/commit/22140f9ff814b30784cf6a212855f4f7dbeec6ce))
* transport-mode selector, backfill statistics, hybrid MPPT fix ([#242](https://github.com/KRoperUK/sungrow-hass/issues/242)) ([f8b456b](https://github.com/KRoperUK/sungrow-hass/commit/f8b456be99919ab763cf5a90bb9a02e3016915a1))
* zeroconf discovery of WiNet-S for cloud-free local Modbus setup ([#159](https://github.com/KRoperUK/sungrow-hass/issues/159) phase 3) ([93727f1](https://github.com/KRoperUK/sungrow-hass/commit/93727f18d6aa8836291d298ccd52778942de1184))


### Bug Fixes

* correct Modbus-only entry options + unload ([#159](https://github.com/KRoperUK/sungrow-hass/issues/159)) ([6429b73](https://github.com/KRoperUK/sungrow-hass/commit/6429b73ed4a0b0136f7cc062d05ff211dba2f22b))
* correct Modbus-only entry options + unload ([#159](https://github.com/KRoperUK/sungrow-hass/issues/159)) ([6429b73](https://github.com/KRoperUK/sungrow-hass/commit/6429b73ed4a0b0136f7cc062d05ff211dba2f22b))
* correct Modbus-only entry options + unload ([#159](https://github.com/KRoperUK/sungrow-hass/issues/159)) ([79165c3](https://github.com/KRoperUK/sungrow-hass/commit/79165c37eab1933c492d793b5fe08913c1ab88df))
* default unitless battery SOC sensors to % ([062152f](https://github.com/KRoperUK/sungrow-hass/commit/062152f29c7335b54bd0f75ea6fcc38f269c1a23))
* default unitless battery SOC sensors to % ([4f7fb63](https://github.com/KRoperUK/sungrow-hass/commit/4f7fb63bd6825318cfe7f0e49d2001773defb506)), closes [#228](https://github.com/KRoperUK/sungrow-hass/issues/228)
* derive Modbus daily_yield from total_yield since local midnight ([5497cfc](https://github.com/KRoperUK/sungrow-hass/commit/5497cfcc817091dc1fc624d11f79993a004c06ac))
* hybrid local+cloud — derived daily, merge local-first, units & provenance ([8221653](https://github.com/KRoperUK/sungrow-hass/commit/8221653da4cd21040909f5e4da064b41699d8d34))
* Modbus-only entry reconfigure edits host, not cloud credentials ([#159](https://github.com/KRoperUK/sungrow-hass/issues/159)) ([07b90ad](https://github.com/KRoperUK/sungrow-hass/commit/07b90adb0d068b4585aea0eca81671ac3cabea12))
* Modbus-only entry reconfigure edits host, not cloud credentials ([#159](https://github.com/KRoperUK/sungrow-hass/issues/159)) ([07b90ad](https://github.com/KRoperUK/sungrow-hass/commit/07b90adb0d068b4585aea0eca81671ac3cabea12))
* Modbus-only entry reconfigure edits host, not cloud credentials ([#159](https://github.com/KRoperUK/sungrow-hass/issues/159)) ([d19138d](https://github.com/KRoperUK/sungrow-hass/commit/d19138dbc0215f47404909eb0ba54923f7782c2b))
* nest all local Modbus sensors under the inverter and clean up stale plant device ([160388d](https://github.com/KRoperUK/sungrow-hass/commit/160388d0d22b8e262d58bd96d41b4589606813dd))
* nest all local Modbus sensors under the inverter and clean up stale plant device ([7d9e1b5](https://github.com/KRoperUK/sungrow-hass/commit/7d9e1b50422ad575242612a069261961788350ec))
* never log the OAuth authorization code or raw callback params ([0a84e8e](https://github.com/KRoperUK/sungrow-hass/commit/0a84e8ec29316f03f78c5327e74a90081fbf6a93))
* redact plant/device names from diagnostics (leak a home address) ([#210](https://github.com/KRoperUK/sungrow-hass/issues/210)) ([02919cb](https://github.com/KRoperUK/sungrow-hass/commit/02919cb553c0df71e51aae1e614a5e6f0a46f303))
* remove speculative SG-RS high registers and skip unsupported Modbus blocks ([bf74900](https://github.com/KRoperUK/sungrow-hass/commit/bf749001fc99890e6e7e5c86bdff425eca750714))
* satisfy mypy on daily_yield unpack and optional config_entry ([6422192](https://github.com/KRoperUK/sungrow-hass/commit/6422192ffdef1e1599f23b2529e6e34f0af726df))
* skip unsupported Modbus blocks and remove speculative SG-RS high registers ([124ca5c](https://github.com/KRoperUK/sungrow-hass/commit/124ca5cf5bd1b4a8115017a7e34d7c81ebe14eed))
* switch Energy Management Mode when forcing charge/discharge ([0abc0d9](https://github.com/KRoperUK/sungrow-hass/commit/0abc0d9dbcdf962f5780bd524ed73ffcf3110ae1))
* switch Energy Management Mode when forcing charge/discharge ([5d8dc84](https://github.com/KRoperUK/sungrow-hass/commit/5d8dc84347357b1e3fd9b25a2bc5ff1cbd97ddd3)), closes [#231](https://github.com/KRoperUK/sungrow-hass/issues/231)
* translate new local-modbus strings and resolve mypy/ruff lint failures ([8158e5e](https://github.com/KRoperUK/sungrow-hass/commit/8158e5ea54c7fb2d0ebc544c42f73f3cffc4525b))
* translations, lint and extended Modbus maps for PR [#236](https://github.com/KRoperUK/sungrow-hass/issues/236) follow-up ([ab627da](https://github.com/KRoperUK/sungrow-hass/commit/ab627da00c8209684ea5d91bdfcd69728f867eeb))

## [3.4.1](https://github.com/KRoperUK/sungrow-hass/compare/v3.4.0...v3.4.1) (2026-07-06)


### Bug Fixes

* harden the EMS heartbeat lifecycle against reload/unload races ([#208](https://github.com/KRoperUK/sungrow-hass/issues/208)) ([f0c13ab](https://github.com/KRoperUK/sungrow-hass/commit/f0c13abae327ee92db2919cba0805b0416fe01da))
* keep rate-limit backoff on transient errors; fix ESS operating-status collision ([ed815ca](https://github.com/KRoperUK/sungrow-hass/commit/ed815ca7f67502d4fda86984b16e8d0c7411ec96))
* keep rate-limit backoff on transient errors; fix ESS operating-status collision ([eabc140](https://github.com/KRoperUK/sungrow-hass/commit/eabc140d51d296aa3596888bef81fcd40d4a549d))
* mark write-only dispatch controls as assumed_state ([9737157](https://github.com/KRoperUK/sungrow-hass/commit/9737157f8005509dde516f22ce92e837954368f8))
* mark write-only dispatch controls as assumed_state ([9737157](https://github.com/KRoperUK/sungrow-hass/commit/9737157f8005509dde516f22ce92e837954368f8))
* mark write-only dispatch controls as assumed_state ([69c541d](https://github.com/KRoperUK/sungrow-hass/commit/69c541db6cf9ffaa5fccbbdc6877261511ad6418))
* normalise the ℃ unit glyph to °C; record tariff sensors as statistics ([8d9297c](https://github.com/KRoperUK/sungrow-hass/commit/8d9297c97598f66a3cc9344ad7ed8ddc2a95013d))
* normalise the ℃ unit glyph to °C; record tariff sensors as statistics ([8d9297c](https://github.com/KRoperUK/sungrow-hass/commit/8d9297c97598f66a3cc9344ad7ed8ddc2a95013d))
* normalise the ℃ unit glyph to °C; record tariff sensors as statistics ([30db2c8](https://github.com/KRoperUK/sungrow-hass/commit/30db2c8f4d78ac5ba7e63c26786194c1c0c3a2eb))

## [3.4.0](https://github.com/KRoperUK/sungrow-hass/compare/v3.3.0...v3.4.0) (2026-07-06)


### Features

* acronym names, diagnostic icons & integer counts for device sensors ([bb1a01a](https://github.com/KRoperUK/sungrow-hass/commit/bb1a01a34437ea1fdb4a0c3ca572b982df259f1f))
* add battery cell/module health sensors ([#180](https://github.com/KRoperUK/sungrow-hass/issues/180)) ([77d976a](https://github.com/KRoperUK/sungrow-hass/commit/77d976ab8f5c70f97f4185f6d192a6fb546d2c69))
* add per-string DC voltage & current sensors ([#189](https://github.com/KRoperUK/sungrow-hass/issues/189)) ([#192](https://github.com/KRoperUK/sungrow-hass/issues/192)) ([2bf70c2](https://github.com/KRoperUK/sungrow-hass/commit/2bf70c2ad1d58889d7f0ae18e623cb4c7d7861f5))
* add reactive-power / power-factor dispatch controls ([#181](https://github.com/KRoperUK/sungrow-hass/issues/181)) ([#190](https://github.com/KRoperUK/sungrow-hass/issues/190)) ([3f5e399](https://github.com/KRoperUK/sungrow-hass/commit/3f5e399406554396e934c193f17b38b9c0dc06b4))
* expand per-device diagnostic sensors (inverter grid health, meter) ([#179](https://github.com/KRoperUK/sungrow-hass/issues/179)) ([6149850](https://github.com/KRoperUK/sungrow-hass/commit/61498500270a5eeb15d7a873081d64126bb1d1e6))
* icons for plant-detail sensors + power_fraction ([1667654](https://github.com/KRoperUK/sungrow-hass/commit/16676546797fd49463f967c2e5f359cd45690972))
* model each physical device as a nested HA device ([#158](https://github.com/KRoperUK/sungrow-hass/issues/158)) ([#184](https://github.com/KRoperUK/sungrow-hass/issues/184)) ([e9a0777](https://github.com/KRoperUK/sungrow-hass/commit/e9a07777326ba258f3c4e95d1507ef5843b462fb))
* signal-strength device class + connectivity icon ([ccf01b6](https://github.com/KRoperUK/sungrow-hass/commit/ccf01b6cd2994ff43cef31c77a6ed0fbd85eccf7))
* signal-strength device class + connectivity icon ([5f7e526](https://github.com/KRoperUK/sungrow-hass/commit/5f7e526ba9c45bf5b465005033748bf3e19534db))
* surface operating-status reason on the Fault binary sensor ([#182](https://github.com/KRoperUK/sungrow-hass/issues/182)) ([#201](https://github.com/KRoperUK/sungrow-hass/issues/201)) ([1a83a07](https://github.com/KRoperUK/sungrow-hass/commit/1a83a073f379a2b2e52da10c97a1fb4363ce72a1))
* surface plant-level diagnostics & tariffs from getPowerStationDetail ([#178](https://github.com/KRoperUK/sungrow-hass/issues/178)) ([#187](https://github.com/KRoperUK/sungrow-hass/issues/187)) ([99a0f61](https://github.com/KRoperUK/sungrow-hass/commit/99a0f612563c8fb75bfcfaa7d74f51c550a2d0b9))
* time-limited auto-revert for forced dispatch ([#157](https://github.com/KRoperUK/sungrow-hass/issues/157)) ([#191](https://github.com/KRoperUK/sungrow-hass/issues/191)) ([7b14f86](https://github.com/KRoperUK/sungrow-hass/commit/7b14f86cbadb44a8e5c0b37091a3585f3938009c))


### Bug Fixes

* bump pysolarcloud to 0.10.1 to restore per-device sensors ([#194](https://github.com/KRoperUK/sungrow-hass/issues/194)) ([aef9643](https://github.com/KRoperUK/sungrow-hass/commit/aef96439bfea342fecb2c22a74ff538f382269cc))
* bump pysolarcloud to 0.10.2 — restore inverter per-device sensors ([66f0728](https://github.com/KRoperUK/sungrow-hass/commit/66f0728d91ec68321bce91d36648987316084a77))
* bump pysolarcloud to 0.10.3 — chunk realtime point_id_list (100-point cap) ([1d32f1a](https://github.com/KRoperUK/sungrow-hass/commit/1d32f1ac90ca077e5be677222af30a7d19abca6e))
* bump pysolarcloud to 0.10.3 — chunk realtime point_id_list (100-point cap) ([1d32f1a](https://github.com/KRoperUK/sungrow-hass/commit/1d32f1ac90ca077e5be677222af30a7d19abca6e))
* bump pysolarcloud to 0.10.3 — chunk realtime point_id_list (100-point cap) ([6a17c64](https://github.com/KRoperUK/sungrow-hass/commit/6a17c64b60a80cec1abc1e631788125f730e1d28))

## [3.3.0](https://github.com/KRoperUK/sungrow-hass/compare/v3.2.0...v3.3.0) (2026-07-06)


### Features

* add a per-device fault/alarm binary sensor ([#151](https://github.com/KRoperUK/sungrow-hass/issues/151)) ([#166](https://github.com/KRoperUK/sungrow-hass/issues/166)) ([436dd88](https://github.com/KRoperUK/sungrow-hass/commit/436dd885bda443c07089094d4ea260ad32d33141))
* add device connectivity, commissioning date & WLAN signal strength ([#149](https://github.com/KRoperUK/sungrow-hass/issues/149)) ([1f2a775](https://github.com/KRoperUK/sungrow-hass/commit/1f2a775dccced032e80d995ba52c816825da3075))
* back off the poll interval when rate-limited ([#156](https://github.com/KRoperUK/sungrow-hass/issues/156)) ([948bcf0](https://github.com/KRoperUK/sungrow-hass/commit/948bcf0f0512f495846c98c24adee66e976ea76d))
* enrich device registry with model/serial/manufacturer ([#149](https://github.com/KRoperUK/sungrow-hass/issues/149)) ([#162](https://github.com/KRoperUK/sungrow-hass/issues/162)) ([b1430dc](https://github.com/KRoperUK/sungrow-hass/commit/b1430dcc76783057e07bc8bc5aa8173ae358c2e7))
* expose battery/ESS device-level sensors for hybrid users ([#154](https://github.com/KRoperUK/sungrow-hass/issues/154)) ([0d7edbf](https://github.com/KRoperUK/sungrow-hass/commit/0d7edbf13d9c52cf78551d52cc23ff36486f4263))
* expose inverter device-level diagnostic sensors ([#149](https://github.com/KRoperUK/sungrow-hass/issues/149)) ([#165](https://github.com/KRoperUK/sungrow-hass/issues/165)) ([5886c8d](https://github.com/KRoperUK/sungrow-hass/commit/5886c8d13853ba035a44cbc1f8d052d7273f361b))
* raise HA Repair issues for whitelist & rate-limit errors ([#153](https://github.com/KRoperUK/sungrow-hass/issues/153)) ([#171](https://github.com/KRoperUK/sungrow-hass/issues/171)) ([e065ee0](https://github.com/KRoperUK/sungrow-hass/commit/e065ee07a06745a9fbf1cc5da4f62fc7f7857607))


### Bug Fixes

* delete stale main RC prereleases for released versions ([#146](https://github.com/KRoperUK/sungrow-hass/issues/146)) ([c596524](https://github.com/KRoperUK/sungrow-hass/commit/c5965249776a057e1460fec77f0ba5aa853b3ea2))
* hide battery-only dispatch controls on PV-only plants ([#148](https://github.com/KRoperUK/sungrow-hass/issues/148)) ([#150](https://github.com/KRoperUK/sungrow-hass/issues/150)) ([f58d8aa](https://github.com/KRoperUK/sungrow-hass/commit/f58d8aa1757bf4f742b5aa4cd48d524a72886279))
* pass ps_key_list to device realtime; bump pysolarcloud to 0.9.1 ([#155](https://github.com/KRoperUK/sungrow-hass/issues/155)) ([#163](https://github.com/KRoperUK/sungrow-hass/issues/163)) ([cd8bbc7](https://github.com/KRoperUK/sungrow-hass/commit/cd8bbc7dcf519c5bb3363a4782abf3b8b1715a2a))
* ride out transient poll failures instead of flapping unavailable ([#152](https://github.com/KRoperUK/sungrow-hass/issues/152)) ([#167](https://github.com/KRoperUK/sungrow-hass/issues/167)) ([cd3014d](https://github.com/KRoperUK/sungrow-hass/commit/cd3014d1f8194d42f1f68b83cecb8b8120aeb86b))

## [3.2.0](https://github.com/KRoperUK/sungrow-hass/compare/v3.1.0...v3.2.0) (2026-07-04)


### Features

* present capacity-factor ratios as percentages ([#141](https://github.com/KRoperUK/sungrow-hass/issues/141)) ([c60000c](https://github.com/KRoperUK/sungrow-hass/commit/c60000c57c67cbfb1fd24fda515ffe8ef8d11a19))


### Bug Fixes

* stringify dispatch device uuid so the device isn't pruned ([#142](https://github.com/KRoperUK/sungrow-hass/issues/142)) ([11ce9d1](https://github.com/KRoperUK/sungrow-hass/commit/11ce9d119262068ccb41fd9e42add81888ab6276))

## [3.1.0](https://github.com/KRoperUK/sungrow-hass/compare/v3.0.0...v3.1.0) (2026-07-04)


### Features

* adopt pysolarcloud 0.9.0 typed exceptions for auth classification ([#135](https://github.com/KRoperUK/sungrow-hass/issues/135)) ([0b814eb](https://github.com/KRoperUK/sungrow-hass/commit/0b814eb4657e467f76b9254e1b383e3d6526402a)), closes [#131](https://github.com/KRoperUK/sungrow-hass/issues/131)
* clearer log messages for iSolarCloud whitelist rejections (E918/E919) ([#133](https://github.com/KRoperUK/sungrow-hass/issues/133)) ([7210c37](https://github.com/KRoperUK/sungrow-hass/commit/7210c37dc6ac3cf5d55cf4dfb1b5856e915e037e))


### Bug Fixes

* anonymise device uuid keys in diagnostics per-device realtime ([#128](https://github.com/KRoperUK/sungrow-hass/issues/128)) ([744555b](https://github.com/KRoperUK/sungrow-hass/commit/744555b66cfefbdea7938aaaa424325d87849618)), closes [#122](https://github.com/KRoperUK/sungrow-hass/issues/122)
* don't create sensors for points with no usable reading ([#132](https://github.com/KRoperUK/sungrow-hass/issues/132)) ([bd0ef0e](https://github.com/KRoperUK/sungrow-hass/commit/bd0ef0e13315da2bccddff5386c39025ec5a6d08))

## [2.0.0](https://github.com/KRoperUK/sungrow-hass/compare/v1.0.0...v2.0.0) (2026-07-02)


### ⚠ BREAKING CHANGES

* first-time setup now creates the hub immediately and completes
authorization via a follow-up reauth prompt, instead of authorizing inside the
initial config flow. Existing configured entries are unaffected.

Co-authored-by: Claude Opus 4.8 <noreply@anthropic.com>

### Features

* auto-start OAuth redirect with manual code/URL fallback ([#46](https://github.com/KRoperUK/sungrow-hass/issues/46)) ([492fa4a](https://github.com/KRoperUK/sungrow-hass/commit/492fa4a5e85d47a2b1fb52922a9296d3a982bb6b))
* create the hub first, then authorize via reauth ([#71](https://github.com/KRoperUK/sungrow-hass/issues/71)) ([579479b](https://github.com/KRoperUK/sungrow-hass/commit/579479ba21a0e7801fd0036e26e0ef1c4027963a))
* **diagnostics:** capture all devices + per-device realtime for [#18](https://github.com/KRoperUK/sungrow-hass/issues/18) ([#67](https://github.com/KRoperUK/sungrow-hass/issues/67)) ([4d4dd54](https://github.com/KRoperUK/sungrow-hass/commit/4d4dd546ba6509ad9f96f5741ec7d8be57a6c690))
* harden OAuth callback, expand tests, add repo hygiene ([#38](https://github.com/KRoperUK/sungrow-hass/issues/38)) ([ebb9968](https://github.com/KRoperUK/sungrow-hass/commit/ebb9968e68416678eaca2a1081e3010f85334e7f)), closes [#18](https://github.com/KRoperUK/sungrow-hass/issues/18)
* Home Assistant quality-scale compliance (Batch B) ([#62](https://github.com/KRoperUK/sungrow-hass/issues/62)) ([c956194](https://github.com/KRoperUK/sungrow-hass/commit/c9561943f656448d0c9ceaff4a4b55bd3e365643)), closes [#50](https://github.com/KRoperUK/sungrow-hass/issues/50)
* sub-minute polling intervals (seconds, min 10 s) ([#43](https://github.com/KRoperUK/sungrow-hass/issues/43)) ([f180ad1](https://github.com/KRoperUK/sungrow-hass/commit/f180ad1fbf4105dc2dca8c4f58a97d7751186cae)), closes [#40](https://github.com/KRoperUK/sungrow-hass/issues/40)


### Bug Fixes

* correct icon and alias for battery SoC sensor ([#39](https://github.com/KRoperUK/sungrow-hass/issues/39)) ([#45](https://github.com/KRoperUK/sungrow-hass/issues/45)) ([077b49a](https://github.com/KRoperUK/sungrow-hass/commit/077b49aacc52ec9a05863fb1c3b7bfa94d6cfdb5))
* **dispatch:** select ESS device when device_type is a DeviceType enum ([#68](https://github.com/KRoperUK/sungrow-hass/issues/68)) ([6919bf3](https://github.com/KRoperUK/sungrow-hass/commit/6919bf3448fd88925a24d2e3f50e3f421e283df0))
* handle OAuth callback when iSolarCloud strips flow_id query param ([#41](https://github.com/KRoperUK/sungrow-hass/issues/41)) ([cf5ef83](https://github.com/KRoperUK/sungrow-hass/commit/cf5ef83de298370cd3689feb495c7b5bc03826e1))
* harden heartbeat lifecycle, entity availability, and secret logging ([#48](https://github.com/KRoperUK/sungrow-hass/issues/48)) ([51dee14](https://github.com/KRoperUK/sungrow-hass/commit/51dee1448cd866f110e41c5f6675bbdbc8274f9a))
* register OAuth callback view during the config flow (first-install 404) ([#69](https://github.com/KRoperUK/sungrow-hass/issues/69)) ([329a155](https://github.com/KRoperUK/sungrow-hass/commit/329a155750d9f4be83a85dc3b5e17e73d3dff474))
* use one bare redirect_uri for auth + token exchange (invalid auth) ([#73](https://github.com/KRoperUK/sungrow-hass/issues/73)) ([3b979c2](https://github.com/KRoperUK/sungrow-hass/commit/3b979c28ca92093d36bd7125d0fe33c07260cb56))

## [1.0.0](https://github.com/KRoperUK/sungrow-hass/compare/v0.2.3...v1.0.0) (2026-07-02)


### ⚠ BREAKING CHANGES

* automatic OAuth callback handling (#35)

### Features

* automatic OAuth callback handling ([#35](https://github.com/KRoperUK/sungrow-hass/issues/35)) ([5b17efe](https://github.com/KRoperUK/sungrow-hass/commit/5b17efeeed3abbf1e3398833aeb07777b136625f)), closes [#34](https://github.com/KRoperUK/sungrow-hass/issues/34)
* dispatch control, extra measure points, sensor aliases, forked API client ([#33](https://github.com/KRoperUK/sungrow-hass/issues/33)) ([a30e4f2](https://github.com/KRoperUK/sungrow-hass/commit/a30e4f220aaf8dfeab420d61903854cb763a4f96)), closes [#7](https://github.com/KRoperUK/sungrow-hass/issues/7) [#17](https://github.com/KRoperUK/sungrow-hass/issues/17) [#31](https://github.com/KRoperUK/sungrow-hass/issues/31) [#18](https://github.com/KRoperUK/sungrow-hass/issues/18)

## [0.2.3](https://github.com/KRoperUK/sungrow-hass/compare/v0.2.2...v0.2.3) (2026-06-08)


### Bug Fixes

* persist refreshed tokens and harden setup ([#23](https://github.com/KRoperUK/sungrow-hass/issues/23)) ([2d579fd](https://github.com/KRoperUK/sungrow-hass/commit/2d579fd3af9ca2ba3836fe3ccaa2963683d69d7b)), closes [#14](https://github.com/KRoperUK/sungrow-hass/issues/14) [#15](https://github.com/KRoperUK/sungrow-hass/issues/15) [#20](https://github.com/KRoperUK/sungrow-hass/issues/20) [#21](https://github.com/KRoperUK/sungrow-hass/issues/21) [#21](https://github.com/KRoperUK/sungrow-hass/issues/21) [#19](https://github.com/KRoperUK/sungrow-hass/issues/19) [#14](https://github.com/KRoperUK/sungrow-hass/issues/14) [#15](https://github.com/KRoperUK/sungrow-hass/issues/15) [#19](https://github.com/KRoperUK/sungrow-hass/issues/19) [#20](https://github.com/KRoperUK/sungrow-hass/issues/20) [#21](https://github.com/KRoperUK/sungrow-hass/issues/21)
* resolved hassfest warnings ([3b65b4c](https://github.com/KRoperUK/sungrow-hass/commit/3b65b4cb486f5be3bbf66ea34b70b3786013e7a0))
