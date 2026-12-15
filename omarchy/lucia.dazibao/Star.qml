import QtQuick
import QtQuick.Shapes
import qs.Commons
import qs.Commons as Commons

// The five-pointed star of the icon set (icons/star.svg on a 24 grid): accent
// fill over a hard slate shadow 8/512 of its size down. Follows the theme
// accent, so lucia-accent recolours it.
Item {
  id: root
  property real size: 16
  property color color: Commons.Color.accent
  width: size
  height: size

  readonly property string path: "M12.00 2.72L14.39 9.58L21.66 9.74L15.87 14.13L17.97 21.09L12.00 16.95L6.03 21.09L8.13 14.13L2.34 9.74L9.61 9.58Z"

  Shape {
    width: parent.width
    height: parent.height
    y: 0.375 * root.size / 24
    preferredRendererType: Shape.CurveRenderer
    transform: Scale { xScale: root.size / 24; yScale: root.size / 24 }
    ShapePath { fillColor: "#3a4652"; strokeColor: "transparent"; PathSvg { path: root.path } }
  }
  Shape {
    anchors.fill: parent
    preferredRendererType: Shape.CurveRenderer
    transform: Scale { xScale: root.size / 24; yScale: root.size / 24 }
    ShapePath { fillColor: root.color; strokeColor: "transparent"; PathSvg { path: root.path } }
  }
}
