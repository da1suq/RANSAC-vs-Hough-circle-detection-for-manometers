#include <pybind11/pybind11.h>
#include <pybind11/numpy.h>
#include <cmath>
#include <random>
#include <tuple>
#include <limits>
 
namespace py = pybind11;
 
// Вычисляет окружность по трём точкам
// Возвращает false если точки коллинеарны
static bool circle_from_3pts(
    double x1, double y1,
    double x2, double y2,
    double x3, double y3,
    double& cx, double& cy, double& r)
{
    double ax = x2 - x1, ay = y2 - y1;
    double bx = x3 - x1, by = y3 - y1;
    double det = ax * by - ay * bx;
 
    if (std::abs(det) < 1e-6) return false;
 
    double A = ax * ax + ay * ay;
    double B = bx * bx + by * by;
 
    cx = x1 + (by * A - ay * B) / (2.0 * det);
    cy = y1 + (ax * B - bx * A) / (2.0 * det);
    r  = std::sqrt((cx - x1) * (cx - x1) + (cy - y1) * (cy - y1));
 
    return true;
}
 
// RANSAC детекция окружности
// pts — numpy array shape (N, 2) dtype float64
// Возвращает (cx, cy, radius) или (0, 0, -1) если не нашёл
py::tuple ransac_circle(
    py::array_t<double> pts,
    int    num_iters  = 2000,
    double tolerance  = 3.0,
    double min_radius = 135.0,
    double max_radius = 280.0)
{
    auto buf = pts.request();
    if (buf.ndim != 2 || buf.shape[1] != 2)
        throw std::runtime_error("pts must be shape (N, 2)");
 
    const int N = static_cast<int>(buf.shape[0]);
    if (N < 3)
        return py::make_tuple(0.0, 0.0, -1.0);
 
    const double* data = static_cast<double*>(buf.ptr);
 
    std::mt19937 rng(std::random_device{}());
    std::uniform_int_distribution<int> dist(0, N - 1);
 
    int    best_inliers = 0;
    double best_cx = 0, best_cy = 0, best_r = -1;
 
    for (int iter = 0; iter < num_iters; ++iter) {
        // выбираем 3 разные точки
        int i0 = dist(rng);
        int i1, i2;
        do { i1 = dist(rng); } while (i1 == i0);
        do { i2 = dist(rng); } while (i2 == i0 || i2 == i1);
 
        double x1 = data[i0 * 2],     y1 = data[i0 * 2 + 1];
        double x2 = data[i1 * 2],     y2 = data[i1 * 2 + 1];
        double x3 = data[i2 * 2],     y3 = data[i2 * 2 + 1];
 
        double cx, cy, r;
        if (!circle_from_3pts(x1, y1, x2, y2, x3, y3, cx, cy, r))
            continue;
        if (r < min_radius || r > max_radius)
            continue;
 
        // считаем инлаеры
        int inliers = 0;
        for (int j = 0; j < N; ++j) {
            double dx   = data[j * 2]     - cx;
            double dy   = data[j * 2 + 1] - cy;
            double dist_to_circle = std::abs(std::sqrt(dx * dx + dy * dy) - r);
            if (dist_to_circle < tolerance)
                ++inliers;
        }
 
        if (inliers > best_inliers) {
            best_inliers = inliers;
            best_cx      = cx;
            best_cy      = cy;
            best_r       = r;
        }
    }
 
    if (best_r < 0)
        return py::make_tuple(0.0, 0.0, -1.0);
 
    return py::make_tuple(best_cx, best_cy, best_r);
}
 
PYBIND11_MODULE(ransac_circle_cpp, m) {
    m.doc() = "RANSAC circle detection — C++ implementation";
    m.def("ransac_circle", &ransac_circle,
          py::arg("pts"),
          py::arg("num_iters")  = 2000,
          py::arg("tolerance")  = 3.0,
          py::arg("min_radius") = 135.0,
          py::arg("max_radius") = 280.0,
          R"doc(
Detect a circle in a point cloud using RANSAC.
 
Parameters
----------
pts : np.ndarray, shape (N, 2), dtype float64
    Point coordinates (x, y).
num_iters : int
    Number of RANSAC iterations.
tolerance : float
    Inlier threshold in pixels.
min_radius, max_radius : float
    Radius bounds.
 
Returns
-------
(cx, cy, radius) : tuple of float
    Returns (0, 0, -1) if no circle found.
          )doc");
}
 