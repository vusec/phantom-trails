OUTPUT_ARCH( "riscv" )

SECTIONS
{
  . = 0x0;
  .text.init : { *(.text.init) }

  . = 0x1000;
  .table1 : { *(.table1) }

  . = 0x2000;
  .table2 : { *(.table2) }

  . = 0x3000;
  .table3 : { *(.table3) }

  . = 0x4000;
  .u_data : { *(.u_data) }

  . = 0x5000;
  .s_data : { *(.s_data) }

  /* u_text is at 0x6000, inserted by driver binary */
}
