import numpy as np
import pandas as pd
import pytest
from scipy.stats import multivariate_normal

from discriminant_analysis import fit_discriminant
from discriminant_dialog import DiscriminantDialog
from MiniJMP import Minijmp


def training_frame(groups=3):
    rng = np.random.default_rng(19)
    chunks = [rng.normal(size=(8+2*i, 2)) @ np.array([[1+i/3, .4], [.2, 1]]) + 3*i
              for i in range(groups)]
    frame = pd.DataFrame(np.vstack(chunks), columns=['x','y'])
    frame['状态'] = np.repeat(list('ABC'[:groups]), [len(c) for c in chunks])
    return frame


def probability_reference(train, test, method, prior):
    groups = [x[['x','y']].to_numpy() for _, x in train.groupby('状态')]
    covs = [np.cov(g.T) for g in groups]
    if method == 'lda':
        pooled = sum((len(g)-1)*c for g, c in zip(groups, covs))/(len(train)-len(groups))
        covs = [pooled] * len(groups)
    weights = [len(g)/len(train) if prior == 'empirical' else 1/len(groups) for g in groups]
    density = np.column_stack([
        weight * multivariate_normal(mean=g.mean(axis=0), cov=c).pdf(test)
        for g,c,weight in zip(groups,covs,weights)
    ])
    return density / density.sum(axis=1, keepdims=True)


@pytest.mark.parametrize('method', ['lda','qda'])
@pytest.mark.parametrize('prior', ['equal','empirical'])
def test_gaussian_reference_with_new_and_held_out_rows(method, prior):
    frame = training_frame()
    data = frame[['x','y']].to_numpy()
    masked = pd.concat([frame, pd.DataFrame({'x':[0, np.nan], 'y':[2, 2], '状态':[None,'B']})],
                       ignore_index=True)
    result = fit_discriminant(masked, '状态', ['x','y'], method=method, prior=prior, loo=True)
    model = result.model
    assert result.training.valid.tolist() == [True]*len(frame) + [False,False]
    assert (result.training.predicted == result.actual).mean() > .85
    np.testing.assert_allclose(result.training.posterior, probability_reference(frame,data,method,prior))
    loo = np.vstack([probability_reference(frame.drop(i),data[i:i+1],method,prior) for i in range(len(frame))])
    np.testing.assert_allclose(result.cross_validation.posterior, loo)
    new = pd.DataFrame({'X':[0,4,7,np.nan], 'Y':[1,3,6,7]})
    predicted = model.predict(new, ['X','Y'])
    np.testing.assert_allclose(predicted.posterior,
                               probability_reference(frame,new.iloc[:3].to_numpy(),method,prior))
    np.testing.assert_allclose(predicted.posterior.sum(axis=1), 1)
    assert predicted.predicted.tolist() == ['A','B','C']
    centered = data-model.origin
    algebra = []
    for intercept, linear, quadratic in model.coefficients():
        score = intercept + centered @ linear
        if quadratic is not None:
            score += np.einsum('ni,ij,nj->n', centered, quadratic, centered)
        algebra.append(score)
    weights = np.exp(np.column_stack(algebra))
    np.testing.assert_allclose(weights/weights.sum(1,keepdims=True), result.training.posterior)


def test_two_classes_and_covariance_boundaries():
    frame = training_frame(2)
    r = fit_discriminant(frame, '状态', ['x','y'])
    assert r.model.directions.shape == (2, 1)
    frame['z'] = 2 * frame['x']
    with pytest.raises(ValueError, match='奇异'):
        fit_discriminant(frame, '状态', ['x','y','z'])
    small = frame.groupby('状态').head(3)
    with pytest.raises(ValueError, match='留一'):
        fit_discriminant(small,'状态',['x','y'],method='qda',loo=True)


@pytest.mark.parametrize('method', ['lda','qda'])
def test_discriminant_dialog(tk_root, monkeypatch, method):
    monkeypatch.setattr(Minijmp, 'start_logging', lambda self: None)
    def unexpected_error(title, message, **kwargs):
        pytest.fail(message)
    monkeypatch.setattr('discriminant_dialog.messagebox.showerror', unexpected_error)
    previous = set(tk_root.winfo_children())
    app = Minijmp(parent=tk_root)
    table = app.getCurrentTable()
    frame = training_frame()
    table.model.df = frame
    try:
        dialog = DiscriminantDialog(table, frame, app)
        dialog.columns.selection_set(0, 'end')
        dialog.response.current(2)
        dialog.method.current(int(method == 'qda'))
        dialog.prior.current(1)
        dialog.loo.set(True)
        dialog.run_button.invoke()
        assert dialog.result is not None
        assert len(table.pf.fig.axes) == (4 if method == 'lda' else 3)
        record = app.project_results[-1]
        assert record['title'] == '判别分析'
        assert len(record['blocks']) == 10
        assert record['png'].startswith(b'\x89PNG')
        app.addSheet(name='待预测', dataframe=pd.DataFrame({'u':[0,6,np.nan],'v':[1,6,3]}))
        dialog.predict_button.invoke()
        predict = dialog.prediction_window
        predict.sheet.set('待预测')
        predict.select_sheet()
        predict.mapping[0].current(0)
        predict.mapping[1].current(1)
        predict.run_button.invoke()
        prediction = app.project_results[-1]
        assert prediction['source'] == '待预测'
        assert prediction['title'] == '判别分析新观测预测'
        assert len(prediction['blocks']) == 1
    finally:
        tk_root.configure(menu='')
        for widget in set(tk_root.winfo_children()) - previous:
            widget.destroy()


@pytest.mark.parametrize('method', ['lda', 'qda'])
@pytest.mark.parametrize('dtype, invalid', [('Int64', [None]), ('Float64', [None, np.inf])])
def test_numeric_discriminant_matches_gaussian_reference(method, dtype, invalid):
    frame = training_frame()
    predictors = ['x', 'y']
    numeric = frame.assign(状态=pd.array(frame['状态'].map({'A': 0, 'B': 1, 'C': 2}), dtype=dtype))
    invalid_rows = pd.DataFrame({'x': 1., 'y': 1., '状态': pd.array(invalid, dtype=dtype)})
    result = fit_discriminant(pd.concat([numeric, invalid_rows], ignore_index=True),
                              '状态', predictors, method=method, prior='empirical')
    assert result.training.valid.tolist() == [True] * len(frame) + [False] * len(invalid)
    np.testing.assert_array_equal(result.actual, numeric['状态'])
    np.testing.assert_allclose(result.training.posterior,
                               probability_reference(frame, frame[predictors].to_numpy(), method, 'empirical'))


def test_loo_budget_precedes_refits_and_uses_complete_cases(monkeypatch):
    from unittest.mock import Mock

    valid = training_frame()
    missing = pd.DataFrame({'x': np.zeros(2200), 'y': np.nan, '状态': 'A'})
    mask_case = pd.concat([valid, missing], ignore_index=True)
    result = fit_discriminant(mask_case, '状态', ['x', 'y'], loo=True)
    assert result.training.valid.sum() == len(valid)
    assert len(result.cross_validation.predicted) == len(valid)

    too_many = pd.concat([valid] * 67, ignore_index=True)
    fit = Mock()
    monkeypatch.setattr('discriminant_analysis._fit', fit)
    with pytest.raises(ValueError, match='留一交叉验证工作量过大'):
        fit_discriminant(too_many, '状态', ['x', 'y'], loo=True)
    fit.assert_not_called()
