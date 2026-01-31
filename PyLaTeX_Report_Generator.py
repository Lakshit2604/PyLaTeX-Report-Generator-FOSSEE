import sys
import os
from pathlib import Path
from typing import List, Tuple, Union
import numpy as np
import pandas as pd
# PyLaTeX: A Python library for creating LaTeX files.
# We import specific classes to construct the document structure (Document, Section, etc.)
# and to draw graphics (TikZ, Axis, Plot).
from pylatex import Document, Section, Subsection, Tabular, TikZ, Axis, Command, Figure, StandAloneGraphic, Table
# NoEscape allows us to inject raw LaTeX code strings directly without PyLaTeX escaping special characters.
from pylatex.utils import NoEscape

# ==========================================
# Configuration & Constants
# ==========================================

# Colors for the gradient heat map (Blue -> Green -> Red)
# These RGB tuples (0-255) define the color transitions for the plot bars.
GRADIENT_COLORS: List[Tuple[int, int, int]] = [
    (0, 0, 180),    # Deep Blue
    (0, 255, 255),  # Cyan
    (100, 255, 0),  # Bright Green
    (255, 255, 0),  # Yellow
    (255, 0, 0),    # Red
    (128, 0, 0)     # Dark Red
]

# Plotting parameters to control resolution and appearance
PLOT_STEP_SIZE: float = 0.25      # Width of each bar in the histogram-like plot
PLOT_X_MARGIN: float = 0.20       # Extra space at the end of the X-axis
PLOT_X_EXTENSION: float = 0.15    # Small buffer for coordinate calculation
PLOT_DEGREE_SHEAR: int = 1        # Polynomial degree for Shear Force (Linear = 1)
PLOT_DEGREE_MOMENT: int = 2       # Polynomial degree for Bending Moment (Parabolic = 2)

# File paths
EXCEL_FILENAME: str = "Force Table.xlsx"
IMAGE_FILENAME: str = "Simply Supported Beam.png"
OUTPUT_FILENAME: str = "Final_Report"


# ==========================================
# Helper Functions: Color & Graphics
# ==========================================

def interpolate_color(val: float, min_val: float, max_val: float) -> Tuple[float, float, float]:
    """
    Calculates an RGB color for a given value based on its position between min_val and max_val.
    Used to create the gradient effect where color intensity represents the magnitude of force.
    
    Args:
        val: The current value to color.
        min_val: The minimum value in the dataset (start of color scale).
        max_val: The maximum value in the dataset (end of color scale).
        
    Returns:
        A tuple of (R, G, B) floats normalized between 0.0 and 1.0 for LaTeX.
    """
    colors = GRADIENT_COLORS
    
    # Handle edge case where all values are the same (avoid division by zero)
    if max_val == min_val:
        norm = 0.5
    else:
        # Normalize value to a 0.0 - 1.0 range
        norm = (val - min_val) / (max_val - min_val)
    
    # Clamp normalization to ensure it stays within bounds
    norm = max(0.0, min(1.0, norm))
    
    # Determine which two colors in our list strictly bound the value
    num_segments = len(colors) - 1
    segment_len = 1.0 / num_segments
    
    idx = int(norm / segment_len)
    if idx >= num_segments:
        idx = num_segments - 1
        
    # Calculate local ratio between the two identified colors
    t_local = (norm - (idx * segment_len)) / segment_len
    
    c1 = colors[idx]
    c2 = colors[idx+1]
    
    # Linear interpolation for R, G, and B channels
    r = c1[0] + (c2[0] - c1[0]) * t_local
    g = c1[1] + (c2[1] - c1[1]) * t_local
    b = c1[2] + (c2[2] - c1[2]) * t_local
    
    # Return as 0.0-1.0 floats required by LaTeX xcolor
    return (r / 255.0, g / 255.0, b / 255.0)


def get_plot_coords(x_col: Union[List, np.ndarray], 
                   y_col: Union[List, np.ndarray], 
                   degree: int) -> Tuple[np.ndarray, List[float]]:
    """
    Fits a polynomial curve to the data points to ensure smooth plotting logic
    and generates x-y coordinates for the graph.
    """
    # Fit data to a polynomial (linear for Shear, parabolic for Moment)
    coeffs = np.polyfit(list(x_col), list(y_col), degree)
    poly = np.poly1d(coeffs)

    min_x = min(x_col)
    max_x = max(x_col)
    
    # Generate X points at regular intervals (PLOT_STEP_SIZE)
    plot_x = np.arange(min_x, max_x + PLOT_X_EXTENSION, PLOT_STEP_SIZE)
    # Calculate corresponding Y points using the fitted polynomial
    plot_y = [poly(x) for x in plot_x]
    
    return plot_x, plot_y


def draw_colored_rectangles(x_vals: np.ndarray, 
                          y_vals: List[float], 
                          min_v: float, 
                          max_v: float) -> str:
    """
    Generates raw TikZ/LaTeX code to draw a series of colored rectangles representing the graph bars.
    Each rectangle is colored according to its height (y-value).
    """
    tikz_code = ""
    for i in range(len(x_vals) - 1):
        x0 = round(x_vals[i], 3)
        x1 = round(x_vals[i + 1], 3)
        y  = round(y_vals[i], 3)
        
        # Get color for this specific bar height
        r, g, b = interpolate_color(y, min_v, max_v)
        
        # Create a unique color name for this bar (LaTeX requires named colors)
        color_hash = abs(hash(f"{x0}_{y}"))
        col_name = f"col{color_hash}"
        
        # Define the color and draw the filled rectangle
        tikz_code += rf"\definecolor{{{col_name}}}{{rgb}}{{{r:.3f},{g:.3f},{b:.3f}}}"
        tikz_code += rf"\fill[{col_name}](axis cs:{x0},0) rectangle (axis cs:{x1},{y});"
        
    return tikz_code


def draw_gradient_legend(min_val: float, max_val: float, title: str) -> str:
    """
    Generates a vertical gradient bar (legend) using TikZ to show the color scale.
    """
    tikz_code = r"\begin{tikzpicture}"
    
    steps = 50  # Number of small slices to create the smooth gradient look
    bar_width = 0.5
    bar_height = 4.0
    step_height = bar_height / steps
    
    for i in range(steps):
        # Determine height and color for this slice
        ratio = i / (steps - 1)
        val = min_val + (max_val - min_val) * ratio
        r, g, b = interpolate_color(val, min_val, max_val)
        
        col_name = f"legcol{i}"
        y_start = i * step_height
        y_end = (i + 1) * step_height
        
        # Draw the slice
        tikz_code += rf"\definecolor{{{col_name}}}{{rgb}}{{{r:.3f},{g:.3f},{b:.3f}}}"
        tikz_code += rf"\fill[{col_name}] (0,{y_start:.3f}) rectangle ({bar_width},{y_end:.3f});"
        
    # Draw border around the color bar
    tikz_code += rf"\draw (0,0) rectangle ({bar_width},{bar_height});"
    
    # Add textual labels for min and max values
    tikz_code += rf"\node[anchor=west] at ({bar_width + 0.1}, 0) {{{min_val:.1f}}};"
    tikz_code += rf"\node[anchor=west] at ({bar_width + 0.1}, {bar_height}) {{{max_val:.1f}}};"
    
    # Add the title text (e.g., "Shear values") ABOVE the legend
    tikz_code += rf"\node[anchor=south] at ({bar_width/2}, {bar_height + 0.2}) {{\scriptsize {title}}};"
    
    tikz_code += r"\end{tikzpicture}"
    return tikz_code


def create_plot_subsection(doc: Document, 
                         title: str, 
                         description: str,
                         x_data: np.ndarray, 
                         y_data: np.ndarray, 
                         degree: int,
                         baseline_max_x: float,
                         xlabel: str,
                         ylabel: str,
                         legend_title: str):
    """
    Creates a subsection in the report containing:
    1. A text description.
    2. A centered Figure containing the TikZ plot and its gradient legend.
    """
    
    # Get processed coordinates for plotting
    plot_x, plot_y = get_plot_coords(x_data, y_data, degree)
    
    # Determine value ranges for scaling and coloring
    min_val = min(plot_y)
    max_val = max(plot_y)
    x_min_val = min(plot_x)
    x_max_val = max(plot_x)
    
    with doc.create(Subsection(f'{title} Diagram')):
        # 1. Add Text Description
        doc.append(NoEscape(description))
        
        # Add vertical space before the plot starts
        doc.append(NoEscape(r"\par\vspace{3.5cm}"))
        
        # 2. Add Centered Figure (Plot + Legend)
        # Using Figure environment with 'h!' (here) placement preference
        with doc.create(Figure(position='h!')) as plot_fig:
            plot_fig.append(Command('centering'))
            
            # -- Create the TikZ Plot (The Graph) --
            with plot_fig.create(TikZ()) as pic:
                plot_options = NoEscape(
                    rf'axis lines=left, ticks=both, height=6cm, width=12cm, '
                    rf'title={title} Distribution, enlarge x limits=false, '
                    rf'xmin={x_min_val}, xmax={x_max_val}, '
                    rf'ymin={min(min_val, 0)}, ymax={max(max_val, 0)}, '
                    rf'xlabel={{{xlabel}}}, ylabel={{{ylabel}}}'
                )
                
                with pic.create(Axis(options=plot_options)) as plot:
                    # Draw a baseline (x-axis) line in purple
                    plot.append(NoEscape(rf'\draw[purple, thick] (axis cs:0,0) -- (axis cs:{baseline_max_x},0);'))
                    # Draw the colored bars
                    plot.append(NoEscape(draw_colored_rectangles(plot_x, plot_y, min_val, max_val)))
            
            # -- Add Spacing and Legend --
            # Add horizontal space between plot and legend
            plot_fig.append(NoEscape(r"\hspace{0.5cm}")) 
            # Draw the legend
            plot_fig.append(NoEscape(draw_gradient_legend(min_val, max_val, legend_title)))


# ==========================================
# Main Report Generation Function
# ==========================================

def create_pdf():
    # Setup file paths
    current_file_path = Path(__file__).resolve().parent
    excel_file_path = current_file_path / EXCEL_FILENAME
    image_file_path = current_file_path / IMAGE_FILENAME

    # Load data from Excel
    try:
        df = pd.read_excel(excel_file_path)
    except FileNotFoundError:
        print(f"Error: Could not find '{EXCEL_FILENAME}' at {excel_file_path}")
        return

    # -- document Setup --
    # Define page margins and font size (12pt)
    geometry_options = {"tmargin": "2.5cm", "lmargin": "2.5cm", "rmargin": "2.5cm", "bmargin": "2.5cm"}
    doc = Document(geometry_options=geometry_options, documentclass='article', document_options=['12pt'], page_numbers=False)
    
    # -- Formatting Preamble --
    # Redefine section fonts to be larger and bold using raw LaTeX commands
    doc.preamble.append(NoEscape(r'''
\makeatletter
\renewcommand\section{\@startsection {section}{1}{\z@}%
                                   {-3.5ex \@plus -1ex \@minus -.2ex}%
                                   {2.3ex \@plus.2ex}%
                                   {\normalfont\LARGE\bfseries}}
\renewcommand\subsection{\@startsection{subsection}{2}{\z@}%
                                     {-3.25ex\@plus -1ex \@minus -.2ex}%
                                     {1.5ex \@plus .2ex}%
                                     {\normalfont\Large\bfseries}}
\makeatother
'''))
    # Set standard spacing between paragraphs and simple page numbering
    doc.preamble.append(NoEscape(r'\setlength{\parskip}{1em}'))
    doc.preamble.append(NoEscape(r'\pagestyle{plain}'))
    
    # -- 1. Title Page --
    # Manually constructing a title page for maximum control over layout
    doc.append(NoEscape(r'\begin{titlepage}'))
    doc.append(NoEscape(r'\centering')) # Center all text on this page
    
    doc.append(NoEscape(r'\vspace*{3cm}'))
    
    # \Huge sets a very large font size, \textbf makes it bold
    doc.append(NoEscape(r'{\Huge \textbf{Structural Analysis of a Simply Supported Beam} \par}'))
    doc.append(NoEscape(r'\vspace{1cm}'))
    
    doc.append(NoEscape(r'{\Large Shear Force and Bending Moment Distribution Analysis under UDL \par}'))
    
    doc.append(NoEscape(r'\vfill')) # Push following content to the bottom
    
    doc.append(NoEscape(r'{\large \textbf{Submitted by:} \par}'))
    doc.append(NoEscape(r'\vspace{0.5cm}'))
    doc.append(NoEscape(r'{\Large Lakshit Gupta \par}'))
    doc.append(NoEscape(r'{\large Registration ID: 24BAI10476 \par}'))
    
    doc.append(NoEscape(r'\vspace{2cm}'))
    doc.append(NoEscape(r'{\large \today \par}')) # Insert today's date
    
    doc.append(NoEscape(r'\end{titlepage}'))
    doc.append(NoEscape(r'\clearpage')) # Force a page break
    
    # Start page counting from 2 (logically)
    doc.append(NoEscape(r'\setcounter{page}{2}'))
    
    # -- 2. Table of Contents --
    doc.append(NoEscape(r'\tableofcontents'))
    doc.append(NoEscape(r'\clearpage'))

    # -- 3. Introduction --
    with doc.create(Section('Introduction')):
        with doc.create(Subsection('Beam Description')):
            doc.append("This report presents the static structural analysis of a simply supported beam subjected to a Uniformly Distributed Load (UDL) across its entire span. The UDL assumption effectively models scenarios such as the beam's self-weight or a constant superimposed dead load (e.g., a floor slab).")
            
            doc.append("The primary objective is to evaluate the internal equilibrium of the beam by generating the Shear Force Diagram (SFD) and Bending Moment Diagram (BMD). These diagrams identify critical stress points, specifically the locations of zero shear and maximum bending moment, which are governing factors in structural design.")

            # Embed an external image (png) centered in the page
            with doc.create(Figure(position='h!')) as beam_fig:
                beam_fig.add_image(str(image_file_path), width='12cm')
                beam_fig.add_caption('Simply Supported Beam Configuration')
                beam_fig.append(Command('centering'))
             
    doc.append(NoEscape(r'\clearpage'))

    # -- 4. Input Data --
    with doc.create(Section('Input Data')):
        
        # Mathematical Model Section
        with doc.create(Subsection('Mathematical Model')):
            doc.append(NoEscape(r"For a simply supported beam of length $L$ carrying a uniform load $w$ (kN/m), the internal forces are defined by the following analytical functions:"))
            
            # Inline math equations ($...$) for better flow
            doc.append(NoEscape(r"\par\vspace{0.5em} \noindent \textbf{Reaction Forces:} $R_A = R_B = \frac{wL}{2}$"))
            
            doc.append(NoEscape(r"\par\vspace{1em} \noindent \textbf{Shear Force ($V$):}"))
            doc.append(NoEscape(r"The shear force varies linearly along the span:"))
            # Display math ($$...$$) for centered equation
            doc.append(NoEscape(r"$$V(x) = w \left( \frac{L}{2} - x \right)$$"))
            
            doc.append(NoEscape(r"\par\vspace{1em} \noindent \textbf{Bending Moment ($M$):}"))
            doc.append(NoEscape(r"The bending moment follows a parabolic profile, reaching its peak at mid-span:"))
            doc.append(NoEscape(r"$$M(x) = \frac{wx}{2}(L - x)$$"))

        # Data Table Section
        with doc.create(Subsection('Data Acquisition')):
            doc.append(NoEscape(r"The loading data and resulting internal forces were pre-calculated and exported to an Excel datasheet. The table below represents a discretized dataset of the continuous load function, capturing the Shear Force ($V$) and Bending Moment ($M$) at specific intervals along the $x$-axis. This numerical approach ensures accuracy in plotting the response curves."))
        
        # Create a centered table environment
        with doc.create(Table(position='h!')) as table_float:
            table_float.append(Command('centering'))
            # Define standard tabular columns with vertical lines (|c|c|c|)
            with table_float.create(Tabular('|c|c|c|')) as table:
                table.add_hline()
                headers = list(df.columns)
                table.add_row(headers)
                table.add_hline()
                
                # Iterate through dataframe rows and add them to LaTeX table
                for _, row in df.iterrows():
                    table.add_row(list(row))
                    table.add_hline()
    
    doc.append(NoEscape(r'\clearpage'))

    # -- 5. Analysis (Plots) --
    baseline_max_x = df['x'].max() + PLOT_X_MARGIN
    
    with doc.create(Section('Analysis')):
        # Shear Force Section
        sfd_desc = r"The Shear Force Diagram (SFD) below confirms the linear variation expected from a UDL. The shear force is maximum at the supports ($R_A$ and $R_B$) and crosses zero at the mid-span ($L/2$). The sign change indicates the transition from positive to negative shear, which corresponds to the point of maximum bending moment."
        create_plot_subsection(
            doc=doc,
            title='Shear Force',
            description=sfd_desc,
            x_data=df['x'].values,
            y_data=df['Shear force'].values,
            degree=PLOT_DEGREE_SHEAR,
            baseline_max_x=baseline_max_x,
            xlabel='Span (m)',
            ylabel='Shear Force (kN)',
            legend_title='Shear values'
        )
        
        doc.append(NoEscape(r'\clearpage'))
        
        # Bending Moment Section
        bmd_desc = r"The Bending Moment Diagram (BMD) exhibits a parabolic curve, characteristic of uniformly distributed loading. The maximum moment occurs exactly where the shear force is zero. This peak value ($wL^2/8$) dictates the required section modulus for the beam to resist failure in flexure."
        create_plot_subsection(
            doc=doc,
            title='Bending Moment',
            description=bmd_desc,
            x_data=df['x'].values,
            y_data=df['Bending Moment'].values,
            degree=PLOT_DEGREE_MOMENT,
            baseline_max_x=baseline_max_x,
            xlabel='Span (m)',
            ylabel='Bending Moment (kNm)',
            legend_title='Moment values'
        )

    # Generate the final PDF
    try:
        doc.generate_pdf(OUTPUT_FILENAME, clean_tex=False)
        print(f"TeX source saved at '{OUTPUT_FILENAME}.tex'")
        print(f"Success: PDF generated at '{OUTPUT_FILENAME}.pdf'")
    except Exception as e:
        print(f"Error during PDF generation: {e}")
        print(f"You can try manually compiling '{OUTPUT_FILENAME}.tex'")


if __name__ == '__main__':
    create_pdf()