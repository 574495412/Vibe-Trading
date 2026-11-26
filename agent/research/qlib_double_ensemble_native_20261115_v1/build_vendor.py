"""Reproducibly adapt MIT statistical methods to the native array callback."""
from freeze import HERE,ROOT,sha,save
import ast,json
def main():
    source=HERE/'references/double_ensemble.py';text=source.read_text()
    for line in text.splitlines():
        if line.startswith('from ...'):text=text.replace(line+'\n','')
    text=text.replace('import lightgbm as lgb','import logging\nimport lightgbm as lgb')
    text=text.replace('class DEnsembleModel(Model, FeatureInt):','class DEnsembleStatistics:')
    text=text.replace('get_module_logger("DEnsembleModel")','logging.getLogger("DEnsembleStatistics")')
    text=text.replace('        self.ensemble = []','        self.rng = np.random.RandomState(0)\n        self.ensemble = []')
    old='''    def fit(self, dataset: DatasetH):
        df_train, df_valid = dataset.prepare(
            ["train", "valid"], col_set=["feature", "label"], data_key=DataHandlerLP.DK_L
        )'''
    assert old in text;text=text.replace(old,'    def fit_frames(self, df_train, df_valid):')
    text=text.replace('def predict(self, dataset: DatasetH, segment: Union[Text, slice] = "test"):', 'def predict_frame(self, x_test):')
    text=text.replace('        x_test = dataset.prepare(segment, col_set="feature", data_key=DataHandlerLP.DK_I)\n','')
    text=text.replace('np.random.permutation','self.rng.permutation').replace('np.random.choice','self.rng.choice')
    text=text.replace('return pd.Index(set(res_feat))','return pd.Index([f for f in features if f in set(res_feat)])')
    for old,new in [
        ('submodel.predict(x_train_tmp.loc[:, self.sub_features[i_s]].values)','submodel.predict(x_train_tmp.loc[:, self.sub_features[i_s]].values, num_threads=2)'),
        ('model.predict(x_train.values, start_iteration=i_tree, num_iteration=1)','model.predict(x_train.values, start_iteration=i_tree, num_iteration=1, num_threads=2)'),
        ('submodel.predict(x_test.loc[:, feat_sub].values)','submodel.predict(x_test.loc[:, feat_sub].values, num_threads=2)'),
        ('submodel.predict(x_data.values)','submodel.predict(x_data.values, num_threads=2)')]:
        assert old in text;text=text.replace(old,new)
    ast.parse(text)
    target=ROOT/'agent/src/quantlib/vendor_qlib_double_ensemble.py';assert not target.exists();target.write_text(text)
    license=ROOT/'agent/src/quantlib/vendor_qlib_double_ensemble_LICENSE';license.write_bytes((HERE/'references/LICENSE').read_bytes())
    (ROOT/'agent/src/quantlib/vendor_qlib_double_ensemble_NOTICE').write_text('Microsoft Qlib MIT source54355232463878d2eebb91fe0ee5fa7fa1f5976c,qlib/contrib/model/double_ensemble.py.\nNative local statistical adaptation:remove Qlib SDK interfaces;explicit dataframes;logging;per-fitRandomState0;original feature-order after set selection;predictnum_threads2. All sample reweighting,feature importance/bin ratios,loss and boosting logic retained. Not upstream SDK/account or original environment replication.\n')
    save(HERE/'vendor_build_receipt.json',dict(source_sha256=sha(source),native_statistics_sha256=sha(target),source_commit='54355232463878d2eebb91fe0ee5fa7fa1f5976c',before_real_stock_predictions=True,not_qlib_SDK_or_backtest=True))
if __name__=='__main__':main()
