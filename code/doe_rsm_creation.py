"""中心复合与 Box–Behnken 的共享设计参数。"""

from doe_core import DesignSpec


def create_rsm_design(family, factors, responses, *, seed, replicates, center_points=None,
                      blocks=None, ccd_type='CCF', fraction='full', measured=False):
    if family == 'box_behnken':
        from doe_bbd import create_bbd

        spec = DesignSpec('DOE', tuple(factors), tuple(responses), seed=seed, design_type=family,
                          ccd_center_points=center_points, block_count=blocks)
        return create_bbd(spec, replicates, measured=measured)
    if family != 'central_composite':
        raise ValueError('请选择中心复合或 Box–Behnken 设计。')
    from doe_ccd import create_ccd

    fractions = {'full': 0, 'half': 1, 'quarter': 2, 'eighth': 3}
    if fraction not in fractions or ccd_type not in ('CCF', 'CCC'):
        raise ValueError('CCD 类型或分数无效。')
    k = sum(factor.factor_type == 'continuous' for factor in factors)
    if ccd_type == 'CCF':
        if blocks is not None:
            raise ValueError('面心设计（alpha = 1）不能保证区组正交；请选择 CCC 或取消区组。')
        alpha = 1
    else:
        alpha = (2 ** (k - fractions[fraction])) ** .25 if blocks is None else None
    if center_points is None and blocks is None:
        center_points = 5
    spec = DesignSpec('DOE', tuple(factors), tuple(responses), seed=seed, design_type=family, ccd_alpha=alpha,
                      ccd_center_points=center_points, ccd_axial_points=2 * k * replicates,
                      ccd_fraction=None if fraction == 'full' else fraction, block_count=blocks)
    return create_ccd(spec, replicates, measured=measured)
